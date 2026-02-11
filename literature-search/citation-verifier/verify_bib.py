#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "httpx>=0.25.0",
# ]
# ///
"""
Citation Verifier - Verify BibTeX citations against DOI/CrossRef metadata

Usage:
    uv run verify_bib.py reference.bib
    uv run verify_bib.py reference.bib --out report.json
    uv run verify_bib.py reference.bib --fix all --out fixed.bib
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Optional, Tuple
from difflib import SequenceMatcher, unified_diff

import httpx

# Import Zotero API helper for CrossRef lookup
zotero_skill_path = Path(__file__).parent.parent.parent / "zotero-integration" / "zotero"
sys.path.insert(0, str(zotero_skill_path))
try:
    from zotero_api import ZoteroAPI
    HAS_ZOTERO = True
except ImportError:
    HAS_ZOTERO = False

# =============================================================================
# BIBTEX PARSING
# =============================================================================

def parse_bibtex(content: str) -> list[dict]:
    """Parse BibTeX content into list of entries."""
    entries = []
    # Match @type{key, ... }
    pattern = r'@(\w+)\s*\{\s*([^,]+)\s*,([^@]*?)(?=\n@|\Z)'

    for match in re.finditer(pattern, content, re.DOTALL):
        entry_type, key, fields_str = match.groups()
        entry = {
            '_type': entry_type.lower(),
            '_key': key.strip(),
            '_raw': match.group(0)
        }

        # Parse fields
        field_pattern = r'(\w+)\s*=\s*[{"](.*?)[}"](?=\s*,|\s*\}|\s*\n\s*\w+\s*=|\s*$)'
        for field_match in re.finditer(field_pattern, fields_str, re.DOTALL):
            field_name, field_value = field_match.groups()
            # Clean up value
            field_value = re.sub(r'\s+', ' ', field_value.strip())
            field_value = field_value.replace('{', '').replace('}', '')
            entry[field_name.lower()] = field_value

        entries.append(entry)

    return entries


def write_bibtex(entries: list[dict], path: Path):
    """Write entries back to BibTeX format."""
    lines = []
    for entry in entries:
        entry_type = entry.get('_type', 'misc')
        key = entry.get('_key', 'unknown')

        lines.append(f"@{entry_type}{{{key},")

        # Write fields (skip internal ones)
        for field, value in entry.items():
            if field.startswith('_'):
                continue
            # Escape special chars
            value = str(value).replace('&', r'\&')
            lines.append(f"  {field} = {{{value}}},")

        lines.append("}")
        lines.append("")

    path.write_text('\n'.join(lines))


# =============================================================================
# CROSSREF LOOKUP
# =============================================================================

def fetch_crossref(doi: str, cache: dict = None) -> Optional[dict]:
    """Fetch metadata from CrossRef API."""
    if cache and doi in cache:
        return cache[doi]

    try:
        url = f"https://api.crossref.org/works/{doi}"
        headers = {"User-Agent": "CitationVerifier/1.0 (mailto:verify@example.com)"}
        resp = httpx.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        data = resp.json()["message"]

        if cache is not None:
            cache[doi] = data

        return data
    except Exception as e:
        return None


def search_crossref(title: str, author: str = None, limit: int = 3) -> list[dict]:
    """Search CrossRef by title and author."""
    try:
        query = title
        if author:
            query = f"{title} {author}"

        url = "https://api.crossref.org/works"
        params = {"query": query, "rows": limit}
        headers = {"User-Agent": "CitationVerifier/1.0"}
        resp = httpx.get(url, headers=headers, params=params, timeout=30)
        resp.raise_for_status()

        return resp.json()["message"]["items"]
    except:
        return []


def search_openalex(title: str, author: str = None) -> Optional[dict]:
    """Search OpenAlex for paper metadata. Returns DOI and metadata if found."""
    try:
        query = title
        url = "https://api.openalex.org/works"
        params = {
            "search": query,
            "per_page": 3,
            "mailto": "citation-verifier@example.com"
        }
        resp = httpx.get(url, params=params, timeout=30)
        resp.raise_for_status()

        results = resp.json().get("results", [])
        for work in results:
            work_title = work.get("title", "")
            if similarity(normalize_title(title), normalize_title(work_title)) > 0.85:
                doi = work.get("doi", "").replace("https://doi.org/", "") if work.get("doi") else None
                return {
                    "source": "openalex",
                    "doi": doi,
                    "title": work_title,
                    "year": work.get("publication_year"),
                    "authors": [a.get("author", {}).get("display_name", "") for a in work.get("authorships", [])[:3]]
                }
    except:
        pass
    return None


def search_semantic_scholar(title: str, author: str = None) -> Optional[dict]:
    """Search Semantic Scholar for paper metadata. Returns DOI and metadata if found."""
    try:
        url = "https://api.semanticscholar.org/graph/v1/paper/search"
        params = {
            "query": title,
            "limit": 3,
            "fields": "title,year,authors,externalIds"
        }
        resp = httpx.get(url, params=params, timeout=30)
        resp.raise_for_status()

        results = resp.json().get("data", [])
        for paper in results:
            paper_title = paper.get("title", "")
            if similarity(normalize_title(title), normalize_title(paper_title)) > 0.85:
                doi = paper.get("externalIds", {}).get("DOI")
                return {
                    "source": "semantic_scholar",
                    "doi": doi,
                    "title": paper_title,
                    "year": paper.get("year"),
                    "authors": [a.get("name", "") for a in paper.get("authors", [])[:3]]
                }
    except:
        pass
    return None


def search_all_sources(title: str, author: str = None) -> Optional[dict]:
    """Search multiple academic databases for DOI. Returns first match."""
    # Try CrossRef first (most comprehensive)
    candidates = search_crossref(title, author, limit=3)
    for cand in candidates:
        cand_title = cand.get('title', [''])[0] if cand.get('title') else ''
        subtitle = cand.get('subtitle', [''])[0] if cand.get('subtitle') else ''
        if subtitle:
            cand_title = f"{cand_title}: {subtitle}"

        if similarity(normalize_title(title), normalize_title(cand_title)) > 0.85:
            return {
                "source": "crossref",
                "doi": cand.get("DOI"),
                "title": cand_title,
                "crossref_data": cand
            }

    # Try OpenAlex
    result = search_openalex(title, author)
    if result:
        return result

    # Try Semantic Scholar
    result = search_semantic_scholar(title, author)
    if result:
        return result

    return None


def search_all_candidates(title: str, author: str = None, year: str = None) -> list[dict]:
    """Search all sources and return ranked candidates with scores."""
    candidates = []

    # CrossRef
    cr_results = search_crossref(title, author, limit=5)
    for item in cr_results:
        cand_title = get_crossref_title(item) if 'title' in item else ''
        cr_year = extract_year_from_crossref(item)

        # Calculate score
        title_sim = similarity(normalize_title(title), normalize_title(cand_title))
        year_match = 1.0 if (year and cr_year and str(year) == str(cr_year)) else 0.5

        candidates.append({
            'source': 'CrossRef',
            'doi': item.get('DOI'),
            'title': cand_title[:80],
            'year': cr_year,
            'score': round(0.8 * title_sim + 0.2 * year_match, 3),
            'authors': [a.get('family', '') for a in item.get('author', [])[:3]]
        })

    # OpenAlex
    try:
        url = "https://api.openalex.org/works"
        query = f"{title} {author}" if author else title
        params = {"search": query, "per_page": 3, "mailto": "citation-verifier@example.com"}
        resp = httpx.get(url, params=params, timeout=30)
        if resp.status_code == 200:
            for work in resp.json().get("results", []):
                work_title = work.get("title", "")
                work_year = work.get("publication_year")
                doi = work.get("doi", "").replace("https://doi.org/", "") if work.get("doi") else None

                title_sim = similarity(normalize_title(title), normalize_title(work_title))
                year_match = 1.0 if (year and work_year and str(year) == str(work_year)) else 0.5

                candidates.append({
                    'source': 'OpenAlex',
                    'doi': doi,
                    'title': work_title[:80] if work_title else '',
                    'year': work_year,
                    'score': round(0.8 * title_sim + 0.2 * year_match, 3),
                    'authors': [a.get('author', {}).get('display_name', '').split()[-1] for a in work.get('authorships', [])[:3]]
                })
    except:
        pass

    # Semantic Scholar
    try:
        url = "https://api.semanticscholar.org/graph/v1/paper/search"
        params = {"query": title, "limit": 3, "fields": "title,year,authors,externalIds"}
        resp = httpx.get(url, params=params, timeout=30)
        if resp.status_code == 200:
            for paper in resp.json().get("data", []):
                paper_title = paper.get("title", "")
                paper_year = paper.get("year")
                doi = paper.get("externalIds", {}).get("DOI")

                title_sim = similarity(normalize_title(title), normalize_title(paper_title))
                year_match = 1.0 if (year and paper_year and str(year) == str(paper_year)) else 0.5

                candidates.append({
                    'source': 'SemanticScholar',
                    'doi': doi,
                    'title': paper_title[:80] if paper_title else '',
                    'year': paper_year,
                    'score': round(0.8 * title_sim + 0.2 * year_match, 3),
                    'authors': [a.get('name', '').split()[-1] for a in paper.get('authors', [])[:3]]
                })
    except:
        pass

    # Sort by score and deduplicate by DOI
    candidates.sort(key=lambda x: x['score'], reverse=True)
    seen_dois = set()
    unique = []
    for c in candidates:
        if c['doi'] and c['doi'] not in seen_dois:
            seen_dois.add(c['doi'])
            unique.append(c)

    return unique[:8]  # Top 8 candidates


# =============================================================================
# COMPARISON FUNCTIONS
# =============================================================================

def normalize_title(title: str) -> str:
    """Normalize title for comparison."""
    if not title:
        return ""
    # Lowercase, remove punctuation, collapse whitespace
    title = title.lower()
    title = re.sub(r'[^\w\s]', '', title)
    title = re.sub(r'\s+', ' ', title).strip()
    return title


def normalize_author(author: str) -> str:
    """Extract family name from author string."""
    if not author:
        return ""
    # Handle "Last, First" or "First Last"
    if ',' in author:
        return author.split(',')[0].strip().lower()
    parts = author.split()
    return parts[-1].strip().lower() if parts else ""


def similarity(a: str, b: str) -> float:
    """Calculate string similarity (0-1)."""
    return SequenceMatcher(None, a, b).ratio()


def get_crossref_title(crossref: dict) -> str:
    """Get full title from CrossRef, combining title + subtitle if present."""
    title = crossref.get('title', [''])[0] if crossref.get('title') else ''
    subtitle = crossref.get('subtitle', [''])[0] if crossref.get('subtitle') else ''

    if title and subtitle:
        return f"{title}: {subtitle}"
    return title


def compare_entry(entry: dict, crossref: dict, threshold: float = 0.85) -> list[dict]:
    """Compare BibTeX entry against CrossRef metadata."""
    issues = []

    # Title comparison (combine title + subtitle from CrossRef)
    bib_title = normalize_title(entry.get('title', ''))
    cr_title = normalize_title(get_crossref_title(crossref))

    cr_title_full = get_crossref_title(crossref)
    if bib_title and cr_title:
        title_sim = similarity(bib_title, cr_title)
        if title_sim < threshold:
            issues.append({
                'field': 'title',
                'bib': entry.get('title', ''),
                'crossref': cr_title_full,
                'similarity': round(title_sim, 3),
                'severity': 'high' if title_sim < 0.7 else 'medium'
            })

    # Year comparison
    bib_year = entry.get('year', '')
    cr_date_parts = crossref.get('published', {}).get('date-parts', [[]])
    if not cr_date_parts or not cr_date_parts[0]:
        cr_date_parts = crossref.get('issued', {}).get('date-parts', [[]])
    cr_year = str(cr_date_parts[0][0]) if cr_date_parts and cr_date_parts[0] else ''

    if bib_year and cr_year and bib_year != cr_year:
        issues.append({
            'field': 'year',
            'bib': bib_year,
            'crossref': cr_year,
            'severity': 'high'
        })

    # Author comparison (first author family name)
    bib_author = entry.get('author', '')
    cr_authors = crossref.get('author', [])

    if bib_author and cr_authors:
        bib_first = normalize_author(bib_author.split(' and ')[0])
        cr_first = cr_authors[0].get('family', '').lower() if cr_authors else ''

        if bib_first and cr_first and bib_first != cr_first:
            author_sim = similarity(bib_first, cr_first)
            if author_sim < 0.8:
                issues.append({
                    'field': 'author',
                    'bib': bib_first,
                    'crossref': cr_first,
                    'similarity': round(author_sim, 3),
                    'severity': 'medium'
                })

    # Venue comparison
    bib_venue = entry.get('journal', '') or entry.get('booktitle', '')
    cr_venue = crossref.get('container-title', [''])[0] if crossref.get('container-title') else ''

    if bib_venue and cr_venue:
        venue_sim = similarity(bib_venue.lower(), cr_venue.lower())
        if venue_sim < 0.6:
            issues.append({
                'field': 'venue',
                'bib': bib_venue,
                'crossref': cr_venue,
                'similarity': round(venue_sim, 3),
                'severity': 'low'
            })

    # Volume/Issue/Pages
    for field in ['volume', 'issue', 'pages']:
        bib_val = entry.get(field, '')
        cr_field = 'page' if field == 'pages' else field
        cr_val = str(crossref.get(cr_field, ''))

        if bib_val and cr_val and bib_val != cr_val:
            # Normalize page ranges
            if field == 'pages':
                bib_val = bib_val.replace('--', '-')
                cr_val = cr_val.replace('--', '-')

            if bib_val != cr_val:
                issues.append({
                    'field': field,
                    'bib': bib_val,
                    'crossref': cr_val,
                    'severity': 'low'
                })

    return issues


def suggest_fixes(entry: dict, crossref: dict) -> dict:
    """Generate suggested field corrections from CrossRef data."""
    fixes = {}

    # Year
    cr_date_parts = crossref.get('published', {}).get('date-parts', [[]])
    if not cr_date_parts or not cr_date_parts[0]:
        cr_date_parts = crossref.get('issued', {}).get('date-parts', [[]])
    if cr_date_parts and cr_date_parts[0]:
        fixes['year'] = str(cr_date_parts[0][0])

    # Title (combine title + subtitle)
    cr_title = get_crossref_title(crossref)
    if cr_title:
        fixes['title'] = cr_title

    # DOI
    if crossref.get('DOI'):
        fixes['doi'] = crossref['DOI']

    # Volume/Issue/Pages
    if crossref.get('volume'):
        fixes['volume'] = crossref['volume']
    if crossref.get('issue'):
        fixes['issue'] = crossref['issue']
    if crossref.get('page'):
        fixes['pages'] = crossref['page'].replace('-', '--')

    return fixes


# =============================================================================
# FIXER HELPERS
# =============================================================================

def extract_year_from_crossref(cr: dict) -> Optional[int]:
    """Best-effort year extraction from CrossRef message."""
    for key in ("published-print", "published-online", "published", "issued"):
        parts = cr.get(key, {}).get("date-parts", [[]])
        if parts and parts[0]:
            try:
                return int(parts[0][0])
            except Exception:
                continue
    return None


def candidate_score(entry: dict, cr_item: dict) -> float:
    """Score a CrossRef search item against a BibTeX entry.

    Weighted by title similarity, first-author match, and year closeness.
    Returns 0..1.
    """
    # Title
    cand_title = cr_item.get('title', [''])[0] if cr_item.get('title') else ''
    if cr_item.get('subtitle'):
        sub = cr_item.get('subtitle', [''])[0]
        if sub:
            cand_title = f"{cand_title}: {sub}"
    title_sim = similarity(normalize_title(entry.get('title', '')), normalize_title(cand_title))

    # First author
    bib_first = normalize_author((entry.get('author') or '').split(' and ')[0])
    cr_authors = cr_item.get('author', [])
    cr_first = (cr_authors[0].get('family', '') if cr_authors else '').lower()
    author_match = 1.0 if (bib_first and cr_first and bib_first == cr_first) else (0.5 if similarity(bib_first, cr_first) >= 0.8 else 0.0)

    # Year closeness
    bib_year = None
    try:
        bib_year = int(entry.get('year')) if entry.get('year') else None
    except Exception:
        pass
    cr_year = extract_year_from_crossref(cr_item)
    if bib_year and cr_year:
        year_gap = abs(bib_year - cr_year)
        year_score = 1.0 if year_gap == 0 else (0.8 if year_gap == 1 else (0.5 if year_gap <= 3 else 0.0))
    else:
        year_score = 0.5  # unknown

    # Simple weighted blend
    return 0.7 * title_sim + 0.2 * author_match + 0.1 * year_score


def find_best_crossref_candidate(entry: dict, limit: int = 5) -> Tuple[Optional[str], Optional[dict], float, list]:
    """Search CrossRef for the entry title(+author) and pick the best DOI.

    Returns (doi, crossref_item, score, ranked_candidates).
    """
    title = entry.get('title', '')
    author = (entry.get('author') or '').split(' and ')[0] if entry.get('author') else ''
    if not title:
        return None, None, 0.0, []

    items = search_crossref(title, author, limit=limit) or []
    scored = []
    for item in items:
        sc = candidate_score(entry, item)
        scored.append((sc, item))
    scored.sort(key=lambda t: t[0], reverse=True)

    if not scored:
        return None, None, 0.0, []

    best_score, best_item = scored[0]
    best_doi = best_item.get('DOI')
    # Convert to compact ranked list for reporting
    ranked = [{
        'doi': it.get('DOI'),
        'title': (it.get('title') or [''])[0],
        'score': round(sc, 3),
        'year': extract_year_from_crossref(it)
    } for sc, it in scored[:limit]]

    return best_doi, best_item, float(best_score), ranked


def detect_reprint_relation(cr: dict) -> Optional[str]:
    """If CrossRef relation indicates a reprint/version, return original DOI when present."""
    rel = cr.get('relation') or {}
    # Common relation keys to check
    for key in ('is-reprint-of', 'is-version-of', 'is-preprint-of', 'is-original-form-of'):
        data = rel.get(key)
        if isinstance(data, list) and data:
            doi = data[0].get('id') or data[0].get('DOI')
            if doi:
                return doi.replace('https://doi.org/', '')
        elif isinstance(data, dict):
            doi = data.get('id') or data.get('DOI')
            if doi:
                return doi.replace('https://doi.org/', '')
    return None


# =============================================================================
# MAIN VERIFICATION
# =============================================================================

def verify_bibtex(
    bib_path: Path,
    threshold: float = 0.85,
    cache_path: Path = None,
    verbose: bool = False
) -> dict:
    """Verify all entries in a BibTeX file."""

    content = bib_path.read_text()
    entries = parse_bibtex(content)

    # Load cache
    cache = {}
    if cache_path and cache_path.exists():
        cache = json.loads(cache_path.read_text())

    results = {
        'file': str(bib_path),
        'total': len(entries),
        'verified': 0,
        'with_issues': 0,
        'missing_doi': [],
        'unresolvable': [],
        'issues': [],
        'entries': entries  # Keep for fixing
    }

    for entry in entries:
        key = entry.get('_key', 'unknown')
        doi = entry.get('doi', '')

        if verbose:
            print(f"Checking: {key}", file=sys.stderr)

        if not doi:
            # Try to find DOI via multi-source search
            title = entry.get('title', '')
            author = entry.get('author', '').split(' and ')[0] if entry.get('author') else ''

            if title:
                found = search_all_sources(title, author)
                if found and found.get('doi'):
                    doi = found['doi']
                    results['issues'].append({
                        'key': key,
                        'doi': None,
                        'issues': [{
                            'field': 'doi',
                            'bib': '',
                            'crossref': doi,
                            'severity': 'medium',
                            'message': f"DOI found via {found.get('source', 'search')}"
                        }],
                        'suggested_fix': {'doi': doi}
                    })

            if not doi:
                results['missing_doi'].append(key)
                continue

        # Fetch CrossRef metadata
        crossref = fetch_crossref(doi, cache)

        if not crossref:
            results['unresolvable'].append(key)
            continue

        results['verified'] += 1

        # Compare
        issues = compare_entry(entry, crossref, threshold)

        fix_plan = None
        suggested = suggest_fixes(entry, crossref)

        # Handle year mismatch heuristics
        try:
            bib_year_i = int(entry.get('year')) if entry.get('year') else None
        except Exception:
            bib_year_i = None
        cr_year_i = extract_year_from_crossref(crossref)
        if any(i.get('field') == 'year' for i in issues):
            if bib_year_i and cr_year_i and abs(bib_year_i - cr_year_i) <= 1:
                # Likely online vs print; keep bib year (don't overwrite)
                suggested.pop('year', None)
                fix_plan = {
                    'action': 'keep_year',
                    'confidence': 0.95,
                    'notes': 'Year gap <= 1 (online vs print); preserving BibTeX year.'
                }
            else:
                # Investigate further rather than blindly changing year
                fix_plan = {
                    'action': 'review',
                    'confidence': 0.5,
                    'notes': 'Year gap > 1; investigate reprint/wrong DOI before changing.'
                }

        # Wrong DOI detection: if title similarity low or first-author mismatched, search for a better DOI
        title_issue = next((i for i in issues if i.get('field') == 'title'), None)
        author_issue = next((i for i in issues if i.get('field') == 'author'), None)
        venue_issue = next((i for i in issues if i.get('field') == 'venue'), None)

        # Reprint relation: if CrossRef indicates original, prefer original DOI
        original_doi = detect_reprint_relation(crossref)
        if original_doi and original_doi != doi:
            suggested['doi'] = original_doi
            fix_plan = {
                'action': 'replace_doi',
                'confidence': 0.9,
                'notes': 'CrossRef relation indicates original work; replacing reprint DOI.'
            }

        # If mismatch likely wrong paper, try to find correct DOI by search
        elif title_issue and (title_issue.get('similarity', 1) < threshold or author_issue or venue_issue):
            title_sim = title_issue.get('similarity', 0)

            # Conservative check: if original DOI's metadata has matching year AND author,
            # it's likely correct (just has subtitle/formatting differences)
            # Don't auto-replace in this case
            original_credible = False
            if title_sim >= 0.6:  # Reasonably similar title
                year_matches = not any(i.get('field') == 'year' for i in issues)
                author_ok = not author_issue or (author_issue and author_issue.get('similarity', 0) >= 0.5)
                if year_matches and author_ok:
                    original_credible = True

            best_doi, best_item, score, ranked = find_best_crossref_candidate(entry, limit=5)
            # Attach candidates for report transparency
            suggested.setdefault('_candidates', ranked)

            if original_credible:
                # Original DOI likely correct despite title formatting differences
                fix_plan = {
                    'action': 'keep_doi',
                    'confidence': 0.7,
                    'notes': f'Original DOI metadata has matching year/author (title similarity={title_sim:.2f}). Likely subtitle/formatting difference.'
                }
            elif best_doi and best_doi != doi and score >= 0.95:
                # Very high confidence replacement only when original clearly wrong
                suggested = {'doi': best_doi, '_candidates': ranked}
                fix_plan = {
                    'action': 'replace_doi',
                    'confidence': round(score, 3),
                    'notes': 'Very high-confidence title/author match from CrossRef search. Only DOI will be updated.'
                }
            elif best_doi and score >= 0.8:
                # Ambiguous: close match but not absolute — flag for review
                suggested = {'doi': best_doi, '_candidates': ranked}
                fix_plan = {
                    'action': 'review',
                    'confidence': round(score, 3),
                    'notes': 'Possible correct DOI found, but needs manual review.'
                }
            else:
                # No convincing candidate; flag for review
                suggested = {'_candidates': ranked}
                fix_plan = {
                    'action': 'review',
                    'confidence': 0.5,
                    'notes': 'DOI metadata mismatch but no strong replacement found; manual review needed.'
                }

        if issues:
            results['with_issues'] += 1
            results['issues'].append({
                'key': key,
                'doi': doi,
                'issues': issues,
                'suggested_fix': suggested,
                'fix_plan': fix_plan
            })

    # Save cache
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, indent=2))

    return results


def apply_fixes(results: dict, fix_fields: list[str], strategy: str = 'safe') -> list[dict]:
    """Apply fixes to entries based on verification results.

    strategy: 'safe' or 'aggressive'
      - safe: only apply high-confidence replacements, preserve small year gaps, never auto-change year for large gaps
      - aggressive: apply medium-confidence replacements and CrossRef year when large gaps and other fields match
    """
    entries = results['entries']
    issues_by_key = {i['key']: i for i in results['issues']}

    for entry in entries:
        key = entry.get('_key')
        if key not in issues_by_key:
            continue

        item = issues_by_key[key]
        fixes = dict(item.get('suggested_fix', {}))
        plan = item.get('fix_plan') or {}

        # Year policy
        if 'year' in fixes:
            if strategy == 'safe' and plan.get('action') == 'keep_year':
                fixes.pop('year', None)
            elif strategy == 'safe' and plan.get('action') == 'review':
                fixes.pop('year', None)

        # Wrong DOI policy
        action = plan.get('action')
        confidence = float(plan.get('confidence') or 0.0)

        if action == 'keep_doi':
            # Original DOI deemed correct; don't modify
            fixes.pop('doi', None)
        elif action == 'review':
            # Needs manual review; only apply DOI change if aggressive
            if strategy != 'aggressive':
                fixes.pop('doi', None)
        elif action == 'replace_doi':
            # Apply only if confidence passes thresholds
            # safe: require 0.95 confidence for auto-replace
            # aggressive: require 0.8 confidence
            if (strategy == 'safe' and confidence >= 0.95) or (strategy == 'aggressive' and confidence >= 0.8):
                pass  # keep fixes['doi']
            else:
                fixes.pop('doi', None)

        # Strip internal helper key
        fixes.pop('_candidates', None)

        # Field-level gating
        for field, value in fixes.items():
            if 'all' in fix_fields or field in fix_fields:
                if field == 'pages':
                    value = str(value).replace('-', '--')
                entry[field] = value

    return entries


def render_bib_diff(original_text: str, new_entries: list[dict]) -> str:
    """Generate unified diff between original and updated BibTeX text."""
    tmp_path = Path("/tmp/_verify_bib_tmp.bib")
    write_bibtex(new_entries, tmp_path)
    new_text = tmp_path.read_text()
    diff_lines = unified_diff(
        original_text.splitlines(keepends=True),
        new_text.splitlines(keepends=True),
        fromfile='original.bib',
        tofile='fixed.bib'
    )
    return ''.join(diff_lines)


# =============================================================================
# CLI
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description='Verify BibTeX citations against CrossRef')
    parser.add_argument('bibfile', type=Path, help='BibTeX file to verify')
    parser.add_argument('--out', '-o', type=Path, help='Output file (JSON for report, .bib for fix)')
    parser.add_argument('--fix', type=str, help='Fields to fix: doi,title,year,authors,venue,all')
    parser.add_argument('--strategy', choices=['safe','aggressive'], default='safe', help='Fix strategy: safe (default) or aggressive')
    parser.add_argument('--mode', choices=['batch','interactive'], default='batch', help='Confirm fixes interactively or apply in batch')
    parser.add_argument('--diff', type=Path, help='Write unified diff of .bib changes to this path')
    parser.add_argument('--threshold', type=float, default=0.85, help='Title match threshold (0-1)')
    parser.add_argument('--cache', type=Path, help='Cache file for CrossRef responses')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')

    args = parser.parse_args()

    if not args.bibfile.exists():
        print(f"Error: File not found: {args.bibfile}", file=sys.stderr)
        sys.exit(1)

    # Verify
    results = verify_bibtex(
        args.bibfile,
        threshold=args.threshold,
        cache_path=args.cache,
        verbose=args.verbose
    )

    # Apply fixes if requested
    if args.fix:
        fix_fields = [f.strip() for f in args.fix.split(',')]

        # Interactive review prompt (if chosen)
        if args.mode == 'interactive' and results['issues']:
            print("\n" + "="*60)
            print("  INTERACTIVE FIX REVIEW")
            print("="*60)

            entries_by_key = {e.get('_key'): e for e in results['entries']}

            for item in results['issues']:
                key = item['key']
                entry = entries_by_key.get(key, {})
                plan = item.get('fix_plan') or {}
                suggested = item.get('suggested_fix') or {}
                issues = item.get('issues', [])

                print(f"\n{'─'*60}")
                print(f"Entry: {key}")
                print(f"Title: {entry.get('title', 'N/A')[:70]}")
                print(f"Year:  {entry.get('year', 'N/A')}")
                print(f"DOI:   {entry.get('doi', 'N/A')}")
                print(f"{'─'*60}")

                # Show detected issues
                print("Issues detected:")
                for iss in issues:
                    severity = iss.get('severity', 'low').upper()
                    field = iss.get('field')
                    if 'similarity' in iss:
                        print(f"  [{severity}] {field}: similarity={iss['similarity']}")
                        print(f"         BibTeX:   {iss.get('bib', '')[:50]}")
                        print(f"         CrossRef: {iss.get('crossref', '')[:50]}")
                    else:
                        print(f"  [{severity}] {field}: '{iss.get('bib', '')}' → '{iss.get('crossref', '')}'")

                # Show plan
                print(f"\nSuggested action: {plan.get('action', 'none')}")
                print(f"Confidence: {plan.get('confidence', 'N/A')}")
                if plan.get('notes'):
                    print(f"Notes: {plan.get('notes')}")

                # If wrong DOI suspected, search for alternatives
                has_title_issue = any(i.get('field') == 'title' and i.get('similarity', 1) < 0.7 for i in issues)
                has_year_issue = any(i.get('field') == 'year' for i in issues)

                if has_title_issue or (has_year_issue and plan.get('action') in ('review', 'remove_doi')):
                    print(f"\n🔍 Searching academic databases for correct DOI...")
                    title = entry.get('title', '')
                    author = entry.get('author', '').split(' and ')[0] if entry.get('author') else ''
                    year = entry.get('year', '')

                    candidates = search_all_candidates(title, author, year)

                    if candidates:
                        print(f"\nFound {len(candidates)} candidates:")
                        print(f"{'#':<3} {'Score':<6} {'Year':<6} {'Source':<15} {'DOI':<35} {'Title'}")
                        print("-" * 120)
                        for idx, cand in enumerate(candidates, 1):
                            doi_str = cand.get('doi', 'N/A') or 'N/A'
                            print(f"{idx:<3} {cand['score']:<6} {cand.get('year') or '?':<6} {cand['source']:<15} {doi_str:<35} {cand.get('title', '')[:40]}")

                        print("\nOptions:")
                        print("  [1-8] Select candidate DOI")
                        print("  [k]   Keep current DOI")
                        print("  [r]   Remove DOI (mark for manual fix)")
                        print("  [s]   Skip this entry")

                        resp = input("\nYour choice: ").strip().lower()

                        if resp.isdigit() and 1 <= int(resp) <= len(candidates):
                            chosen = candidates[int(resp) - 1]
                            item['suggested_fix'] = {'doi': chosen['doi']}
                            item['_approved'] = True
                            print(f"✓ Will update DOI to: {chosen['doi']}")
                        elif resp == 'k':
                            item['_approved'] = False
                            print("✓ Keeping current DOI")
                        elif resp == 'r':
                            item['suggested_fix'] = {}
                            item['_remove_doi'] = True
                            item['_approved'] = True
                            print("✓ Will remove DOI")
                        else:
                            item['_approved'] = False
                            print("✓ Skipped")
                    else:
                        print("\n⚠ No candidates found in academic databases.")
                        resp = input("Remove DOI? [y/N]: ").strip().lower()
                        if resp == 'y':
                            item['_remove_doi'] = True
                            item['_approved'] = True
                        else:
                            item['_approved'] = False
                else:
                    # Simple approval for minor issues
                    if suggested:
                        print(f"\nSuggested fixes: {suggested}")
                    resp = input("Apply suggested fixes? [y/N]: ").strip().lower()
                    item['_approved'] = (resp == 'y')

        entries = apply_fixes(results, fix_fields, strategy=args.strategy)

        # If interactive, only keep changes for approved entries
        if args.mode == 'interactive' and results['issues']:
            approved_items = {i['key']: i for i in results['issues'] if i.get('_approved')}
            # Reload original content and selectively merge approved changes
            original_entries = parse_bibtex(args.bibfile.read_text())
            by_key_new = {e.get('_key'): e for e in entries}
            merged = []
            for e in original_entries:
                k = e.get('_key')
                if k in approved_items:
                    item = approved_items[k]
                    # Handle DOI removal
                    if item.get('_remove_doi'):
                        e.pop('doi', None)
                        merged.append(e)
                    else:
                        # Apply suggested fixes
                        fixes = item.get('suggested_fix', {})
                        for field, value in fixes.items():
                            if not field.startswith('_'):
                                e[field] = value
                        merged.append(e)
                else:
                    merged.append(e)
            entries = merged

        if args.diff:
            diff_text = render_bib_diff(args.bibfile.read_text(), entries)
            args.diff.write_text(diff_text)
            print(f"Unified diff written to: {args.diff}")

        if args.out and args.out.suffix == '.bib':
            write_bibtex(entries, args.out)
            print(f"Fixed BibTeX written to: {args.out}")
        elif args.mode == 'interactive' or args.diff:
            # No .bib output requested; leave report below
            pass

    # Output report
    report = {
        'file': results['file'],
        'total': results['total'],
        'verified': results['verified'],
        'with_issues': results['with_issues'],
        'missing_doi': results['missing_doi'],
        'unresolvable': results['unresolvable'],
        'issues': results['issues']
    }

    if args.out and args.out.suffix == '.json':
        args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False))
        print(f"Report written to: {args.out}")
    elif not args.fix or (args.out and args.out.suffix != '.bib'):
        # Print summary to stdout
        print(f"\n=== Citation Verification Report ===")
        print(f"File: {report['file']}")
        print(f"Total entries: {report['total']}")
        print(f"Verified (DOI found): {report['verified']}")
        print(f"With issues: {report['with_issues']}")
        print(f"Missing DOI: {len(report['missing_doi'])}")
        print(f"Unresolvable DOI: {len(report['unresolvable'])}")

        if report['issues']:
            print(f"\n--- Issues Found ---")
            for item in report['issues']:
                print(f"\n{item['key']} (DOI: {item['doi'] or 'none'})")
                for issue in item['issues']:
                    sev = issue['severity'].upper()
                    field = issue['field']
                    if 'similarity' in issue:
                        print(f"  [{sev}] {field}: similarity={issue['similarity']}")
                        print(f"    BibTeX:   {issue['bib'][:60]}...")
                        print(f"    CrossRef: {issue['crossref'][:60]}...")
                    else:
                        print(f"  [{sev}] {field}: {issue['bib']} -> {issue['crossref']}")

        if report['missing_doi']:
            print(f"\n--- Missing DOI ---")
            for key in report['missing_doi'][:10]:
                print(f"  {key}")
            if len(report['missing_doi']) > 10:
                print(f"  ... and {len(report['missing_doi']) - 10} more")


if __name__ == '__main__':
    main()
