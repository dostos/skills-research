# Literature Search Skills

Multi-source tools for finding papers, PDFs, abstracts, and citations.

## Skills in This Group

### 1. pdf-finder
Multi-source PDF locator with cascading fallback strategy.

**Sources (in priority order):**
1. Zotero local library (if Zotero app running)
2. Unpaywall (open access via institutional repositories)
3. Semantic Scholar (author preprints and cached versions)
4. arXiv (preprint server)

**Best for:**
- Finding full-text PDFs
- Batch downloading for research
- Parsing PDFs into sections

### 2. abstract-fetcher
Fetch abstracts from multiple APIs with cascading fallback.

**Sources:**
1. Semantic Scholar API (most complete)
2. OpenAlex API (good coverage)
3. Web search (fallback)

**Best for:**
- Getting abstracts for screening
- Building datasets of abstracts
- Quick reference lookup

### 3. citationchaser
Forward and backward citation chasing via Lens.org (web-based).

**Features:**
- Forward: Find papers citing a seed paper
- Backward: Find papers referenced by a paper
- Export to RIS for import to Zotero
- Works with DOI, PMID, or paper title

**Best for:**
- Systematic literature reviews
- Citation snowballing
- Finding related work

### 4. citation-verifier
Verify BibTeX citations against authoritative CrossRef metadata.

**Features:**
- Check title, author, year matches
- Detect missing DOIs
- Auto-correct common issues
- Generate verification reports

**Best for:**
- Quality control before submission
- Fixing citation errors
- Preparing final bibliography

## Setup

### Common Configuration

```bash
# All skills use minimal configuration
# Only pdf-finder needs optional email for Unpaywall

cd ~/.claude/skills/skills-research/literature-search/

# For pdf-finder
cd pdf-finder
cp .env.example .env
nano .env  # Set UNPAYWALL_EMAIL (any valid email)

# Citation verification (no setup needed)
cd ../citation-verifier
# Ready to use!
```

## Common Workflows

### Workflow 1: Find Papers and PDFs

```bash
# 1. Find papers by searching a topic
/citationchaser forward "10.1145/seed-paper" --export results.ris

# 2. Fetch abstracts to decide which to read
/abstract-fetcher batch results.json abstracts.json

# 3. Download PDFs for selected papers
echo "10.1145/paper1
10.1145/paper2" | /pdf-finder --batch /dev/stdin --download ~/Papers
```

### Workflow 2: Citation Verification

```bash
# 1. Export your bibliography from Zotero
/zotero-bibtex --collection "My Project" --out refs.bib

# 2. Verify all citations
/citation-verifier refs.bib --out verification.json

# 3. Auto-fix issues
/citation-verifier refs.bib --fix all --out refs_verified.bib
```

### Workflow 3: Systematic Review

```bash
# 1. Start with seed papers
/citationchaser backward "10.1145/seed-1"
/citationchaser backward "10.1145/seed-2"
/citationchaser backward "10.1145/seed-3" --export results.ris

# 2. Import to Zotero for screening
/ris-to-zotero results.ris --collection "SLR2026" --tag "needs-screening"

# 3. Fetch abstracts for screening
/abstract-fetcher batch papers.json abstracts.json

# 4. Find PDFs for accepted papers
/pdf-finder --batch accepted_dois.txt --download ~/Papers/SLR2026

# 5. Verify final bibliography
/zotero-bibtex --collection "SLR2026" --out references.bib
/citation-verifier references.bib --fix all --out references_final.bib
```

## Configuration Details

### pdf-finder

**Environment Variables:**
- `UNPAYWALL_EMAIL` - Email for Unpaywall API (recommended but optional)
- `ZOTERO_USER_ID`, `ZOTERO_API_KEY` - Inherited from zotero skill

**Setup:**
```bash
# Add to .env or environment
UNPAYWALL_EMAIL=your-email@example.com
```

**Why email for Unpaywall?**
- Required by Unpaywall API terms
- Any valid email works
- Used for API tracking only

### abstract-fetcher

**No configuration needed** - Uses only public APIs.

### citationchaser

**Web-based** - No setup required.

Uses Lens.org API for citation tracking.

### citation-verifier

**No credentials needed** - Uses public CrossRef API.

## Command Reference

### PDF Finder

```bash
# Find by DOI
/pdf-finder "10.1145/3706598"

# Download to directory
/pdf-finder "10.1145/3706598" --download ~/Papers

# Find by Zotero key
/pdf-finder --key ABC123DEF

# Batch processing
/pdf-finder --batch dois.txt --download ~/Papers

# Get JSON output
/pdf-finder "10.1145/3706598" --json

# Parse PDF into sections
/pdf-finder "10.1145/3706598" --download ~/Papers --parse-after
```

### Abstract Fetcher

```bash
# Single DOI
/abstract-fetcher fetch "10.1145/3706598"

# Batch from JSON
/abstract-fetcher batch input.json output.json

# Check status
/abstract-fetcher status results.json
```

### Citation Chaser

```bash
# Backward citations (papers it references)
/citationchaser backward "10.1145/3706598"

# Forward citations (papers citing it)
/citationchaser forward "10.1145/3706598"

# Export to RIS
/citationchaser forward "10.1145/3706598" --export citations.ris

# Different ID formats
/citationchaser backward "doi:10.1145/3706598"
/citationchaser backward "PMID:12345678"
```

### Citation Verifier

```bash
# Check bibliography
/citation-verifier references.bib

# Generate report
/citation-verifier references.bib --out report.json

# Auto-fix
/citation-verifier references.bib --fix all --out fixed.bib

# Interactive mode
/citation-verifier references.bib --interactive
```

## Input/Output Formats

### RIS Format (citationchaser export)

Standard bibliography format imported by:
- Zotero
- Mendeley
- EndNote
- BibDesk
- etc.

Export example:
```
TY  - JOUR
TI  - Paper Title
AU  - Smith, John
PY  - 2023
JF  - Journal Name
DO  - 10.1145/1234567
AB  - Abstract text here...
ER  -
```

### JSON Formats

**Abstract input** (`input.json`):
```json
[
  {"doi": "10.1145/3706598"},
  {"doi": "10.1145/3145816"}
]
```

**Abstract output** (`output.json`):
```json
[
  {
    "doi": "10.1145/3706598",
    "abstract": "This paper presents...",
    "source": "semantic_scholar"
  }
]
```

**Citation verification report**:
```json
{
  "total": 50,
  "valid": 45,
  "warnings": 3,
  "errors": 2,
  "entries": [
    {
      "key": "smith2020",
      "status": "warning",
      "issues": ["Title mismatch"],
      "suggestion": "..."
    }
  ]
}
```

## Performance & Rate Limiting

| Tool | Rate Limit | Speed |
|------|-----------|-------|
| pdf-finder | Varies by source | 1-2 sec/DOI |
| abstract-fetcher | 500 req/5min (Semantic Scholar) | 0.5-1 sec/DOI |
| citationchaser | No public limit | 2-5 sec/query |
| citation-verifier | 1 req/sec (CrossRef) | <100ms/entry |

All tools respect API limits with automatic backoff.

## Troubleshooting

### pdf-finder Issues

**"PDF not found for DOI"**
- Not all papers have open access PDFs
- Try searching manually on journal website
- Check if paper is available in your institution
- Use other skills to get metadata

**"Zotero lookup failed"**
- Ensure Zotero app is running
- Check credentials are set correctly
- Try without Zotero: `/pdf-finder doi --skip-zotero`

### abstract-fetcher Issues

**"Abstract not found"**
- Not all papers have abstracts in APIs
- Try searching directly in Semantic Scholar
- Use other metadata sources

### citation-verifier Issues

**"DOI not found in CrossRef"**
- Not all publications have CrossRef metadata
- Manually verify unusual citations
- Try adding DOI to Zotero first

**"Title mismatch"**
- Check for formatting differences (capitalization, punctuation)
- Verify DOI is correct
- Some journals normalize titles differently

## Tips & Best Practices

1. **Batch processing** - Use batch commands for multiple papers
2. **Rate limiting** - Tools automatically respect API limits
3. **RIS export** - Always export citationchaser results as RIS
4. **Verify before submission** - Use citation-verifier on final bibliography
5. **Combine skills** - Use multiple skills in workflows for best results

## Related Skills

- **[Zotero Integration](../zotero-integration/)** - Manage your library
- **[RIS to Zotero](../conversion-utilities/ris-to-zotero/)** - Import search results
- **[Citation Verifier](./citation-verifier/)** - Verify exports before submission

## Next Steps

- Read individual skill READMEs for detailed docs
- Check main [README](../README.md) for full workflows
- See [Troubleshooting](../README.md#troubleshooting) for common issues
