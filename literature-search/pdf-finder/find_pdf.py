#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "requests>=2.31.0",
#     "httpx>=0.25.0",
# ]
# ///
"""
PDF Finder - Multi-source PDF locator and parser.

Sources: Zotero local -> Unpaywall -> Semantic Scholar -> arXiv
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import requests

# Add zotero skill to path for imports
zotero_skill_path = Path(__file__).parent.parent.parent / "zotero-integration" / "zotero"
sys.path.insert(0, str(zotero_skill_path))

def load_env_from_zshrc():
    """Load environment variables from ~/.zshrc."""
    zshrc = Path.home() / ".zshrc"
    if zshrc.exists():
        with open(zshrc) as f:
            for line in f:
                if line.startswith("export "):
                    match = re.match(r'export\s+(\w+)=["\']?([^"\']+)["\']?', line.strip())
                    if match:
                        key, value = match.groups()
                        if key not in os.environ:
                            os.environ[key] = value

load_env_from_zshrc()


class PDFFinder:
    """Find PDFs from multiple sources."""

    def __init__(self, email: Optional[str] = None):
        self.email = email or os.environ.get("UNPAYWALL_EMAIL", "user@example.com")
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": f"pdf-finder/1.0 ({self.email})"
        })

        # Try to import Zotero API
        try:
            from zotero_api import ZoteroAPI
            self.zotero = ZoteroAPI()
        except ImportError:
            self.zotero = None

    def normalize_doi(self, doi: str) -> str:
        """Normalize DOI by removing URL prefixes."""
        doi = doi.strip()
        for prefix in ["https://doi.org/", "http://doi.org/", "doi:"]:
            if doi.lower().startswith(prefix.lower()):
                doi = doi[len(prefix):]
        return doi

    def find_by_key(self, key: str) -> Optional[dict]:
        """Find PDF by Zotero item key directly.

        Checks local storage first, then tries Zotero web API.

        Returns:
            dict with keys: key, found, source, url, is_local
        """
        if not self.zotero:
            return {"key": key, "found": False, "source": None, "url": None, "is_local": False}

        # 1. Check local storage first
        try:
            pdf_path = self.zotero.get_pdf_path(key)
            if pdf_path and Path(pdf_path).exists():
                return {
                    "key": key,
                    "found": True,
                    "source": "zotero",
                    "url": str(pdf_path),
                    "is_local": True
                }
        except Exception as e:
            print(f"Zotero local lookup failed: {e}", file=sys.stderr)

        # 2. Try Zotero web API (for synced files)
        try:
            # First get attachment key if this is a parent item
            attachment_key = key
            children = self.zotero.item_children(key)
            for child in children:
                if child.get("data", {}).get("itemType") == "attachment":
                    if child.get("data", {}).get("contentType") == "application/pdf":
                        attachment_key = child.get("key")
                        break

            # Get file URL from Zotero API
            url = f"https://api.zotero.org/users/{self.zotero.user_id}/items/{attachment_key}/file"
            headers = {"Zotero-API-Key": self.zotero.api_key}
            resp = self.session.get(url, headers=headers, allow_redirects=False, timeout=10)

            if resp.status_code == 302:
                download_url = resp.headers.get("Location")
                if download_url:
                    return {
                        "key": key,
                        "found": True,
                        "source": "zotero_api",
                        "url": download_url,
                        "is_local": False
                    }
        except Exception as e:
            print(f"Zotero API lookup failed: {e}", file=sys.stderr)

        return {"key": key, "found": False, "source": None, "url": None, "is_local": False}

    def extract_arxiv_id(self, doi: str) -> Optional[str]:
        """Extract arXiv ID from DOI if it's an arXiv DOI."""
        # Handle 10.48550/arXiv.2303.08774 format
        match = re.match(r'10\.48550/arXiv\.(\d+\.\d+)', doi, re.IGNORECASE)
        if match:
            return match.group(1)
        return None

    def find(self, doi: str, skip_zotero: bool = False) -> Optional[dict]:
        """Find PDF for given DOI.

        Returns:
            dict with keys: doi, found, source, url, is_local
        """
        doi = self.normalize_doi(doi)

        # Check if it's an arXiv DOI - handle directly
        arxiv_id = self.extract_arxiv_id(doi)
        if arxiv_id:
            return {
                "doi": doi,
                "found": True,
                "source": "arxiv",
                "url": f"https://arxiv.org/pdf/{arxiv_id}.pdf",
                "is_local": False
            }

        # 1. Check Zotero local
        if not skip_zotero and self.zotero:
            result = self._check_zotero(doi)
            if result:
                return result

        # 2. Check Unpaywall
        result = self._check_unpaywall(doi)
        if result:
            return result

        # 3. Check Semantic Scholar
        result = self._check_semantic_scholar(doi)
        if result:
            return result

        # 4. Check arXiv
        result = self._check_arxiv(doi)
        if result:
            return result

        return {"doi": doi, "found": False, "source": None, "url": None, "is_local": False}

    def _check_zotero(self, doi: str) -> Optional[dict]:
        """Check if PDF exists in local Zotero."""
        try:
            # Get all items and filter by DOI (Zotero search doesn't support DOI filtering well)
            items = self.zotero.items_top(limit=100)
            for item in items:
                item_doi = item.get("data", {}).get("DOI", "")
                if item_doi and item_doi.lower() == doi.lower():
                    key = item.get("key")
                    if key:
                        pdf_path = self.zotero.get_pdf_path(key)
                        if pdf_path and Path(pdf_path).exists():
                            return {
                                "doi": doi,
                                "found": True,
                                "source": "zotero",
                                "url": str(pdf_path),
                                "is_local": True
                            }
        except Exception as e:
            print(f"Zotero check failed: {e}", file=sys.stderr)
        return None

    def _check_unpaywall(self, doi: str) -> Optional[dict]:
        """Check Unpaywall for open access PDF."""
        try:
            url = f"https://api.unpaywall.org/v2/{quote(doi, safe='')}"
            resp = self.session.get(url, params={"email": self.email}, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                # Check best_oa_location first
                oa_loc = data.get("best_oa_location")
                if oa_loc and oa_loc.get("url_for_pdf"):
                    return {
                        "doi": doi,
                        "found": True,
                        "source": "unpaywall",
                        "url": oa_loc["url_for_pdf"],
                        "is_local": False
                    }
                # Check all OA locations
                for loc in data.get("oa_locations", []):
                    if loc.get("url_for_pdf"):
                        return {
                            "doi": doi,
                            "found": True,
                            "source": "unpaywall",
                            "url": loc["url_for_pdf"],
                            "is_local": False
                        }
        except Exception as e:
            print(f"Unpaywall check failed: {e}", file=sys.stderr)
        return None

    def _check_semantic_scholar(self, doi: str) -> Optional[dict]:
        """Check Semantic Scholar for PDF."""
        try:
            url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{quote(doi, safe='')}"
            resp = self.session.get(url, params={"fields": "openAccessPdf,externalIds"}, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                oa_pdf = data.get("openAccessPdf")
                if oa_pdf and oa_pdf.get("url"):
                    return {
                        "doi": doi,
                        "found": True,
                        "source": "semantic_scholar",
                        "url": oa_pdf["url"],
                        "is_local": False
                    }
                # Check for arXiv ID
                ext_ids = data.get("externalIds", {})
                if ext_ids.get("ArXiv"):
                    arxiv_id = ext_ids["ArXiv"]
                    return {
                        "doi": doi,
                        "found": True,
                        "source": "arxiv",
                        "url": f"https://arxiv.org/pdf/{arxiv_id}.pdf",
                        "is_local": False
                    }
        except Exception as e:
            print(f"Semantic Scholar check failed: {e}", file=sys.stderr)
        time.sleep(0.5)  # Rate limiting
        return None

    def _check_arxiv(self, doi: str) -> Optional[dict]:
        """Check arXiv for preprint version."""
        try:
            # Search arXiv API by DOI
            url = "http://export.arxiv.org/api/query"
            resp = self.session.get(url, params={
                "search_query": f'doi:"{doi}"',
                "max_results": 1
            }, timeout=10)
            if resp.status_code == 200 and "<id>http://arxiv.org" in resp.text:
                # Extract arXiv ID from response
                match = re.search(r'<id>http://arxiv\.org/abs/([^<]+)</id>', resp.text)
                if match:
                    arxiv_id = match.group(1)
                    return {
                        "doi": doi,
                        "found": True,
                        "source": "arxiv",
                        "url": f"https://arxiv.org/pdf/{arxiv_id}.pdf",
                        "is_local": False
                    }
        except Exception as e:
            print(f"arXiv check failed: {e}", file=sys.stderr)
        return None

    def download(self, doi: str, output_dir: str = ".", filename: Optional[str] = None) -> Optional[str]:
        """Download PDF for given DOI.

        Returns:
            Path to downloaded file or None if not found.
        """
        result = self.find(doi)
        if not result or not result.get("found"):
            return None

        if result.get("is_local"):
            return result["url"]

        # Download from URL
        try:
            resp = self.session.get(result["url"], timeout=60, stream=True)
            if resp.status_code == 200:
                output_dir = Path(output_dir).expanduser()
                output_dir.mkdir(parents=True, exist_ok=True)

                if not filename:
                    # Use DOI as filename (sanitized)
                    filename = re.sub(r'[^\w\-.]', '_', doi) + ".pdf"

                output_path = output_dir / filename
                with open(output_path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=8192):
                        f.write(chunk)
                return str(output_path)
        except Exception as e:
            print(f"Download failed: {e}", file=sys.stderr)
        return None


class PDFParser:
    """Parse PDF into per-section markdown."""

    def __init__(self):
        try:
            import pymupdf  # PyMuPDF
            self.fitz = pymupdf
        except ImportError:
            try:
                import fitz  # Older PyMuPDF name
                self.fitz = fitz
            except ImportError:
                self.fitz = None
                print("Warning: PyMuPDF not installed. Install with: pip install pymupdf", file=sys.stderr)

    def parse(self, pdf_path: str) -> list[dict]:
        """Parse PDF into sections.

        Returns:
            List of dicts with keys: number, title, content, page_start, page_end
        """
        if not self.fitz:
            raise ImportError("PyMuPDF required for PDF parsing")

        doc = self.fitz.open(pdf_path)
        sections = []
        current_section = None

        # Heading patterns
        heading_patterns = [
            r'^(\d+\.?\s+)(.+)$',  # 1. Introduction, 1 Introduction
            r'^(\d+\.\d+\.?\s+)(.+)$',  # 1.1 Subsection
            r'^([IVX]+\.?\s+)(.+)$',  # I. Introduction
            r'^([A-Z]\.?\s+)(.+)$',  # A. Section
        ]

        common_headings = {
            "abstract", "introduction", "background", "related work",
            "methodology", "methods", "approach", "system", "implementation",
            "evaluation", "results", "experiments", "discussion",
            "conclusion", "conclusions", "future work", "acknowledgments",
            "references", "bibliography", "appendix"
        }

        section_num = 0

        for page_num, page in enumerate(doc):
            blocks = page.get_text("dict")["blocks"]

            for block in blocks:
                if block.get("type") != 0:  # Text block
                    continue

                for line in block.get("lines", []):
                    text = "".join(span.get("text", "") for span in line.get("spans", []))
                    text = text.strip()

                    if not text:
                        continue

                    # Check if this is a heading
                    is_heading = False
                    heading_title = text
                    heading_num = ""

                    # Check patterns
                    for pattern in heading_patterns:
                        match = re.match(pattern, text)
                        if match:
                            heading_num = match.group(1).strip()
                            heading_title = match.group(2).strip()
                            is_heading = True
                            break

                    # Check common headings
                    if not is_heading and text.lower() in common_headings:
                        is_heading = True
                        heading_title = text

                    # Check font size (larger = heading)
                    if not is_heading and line.get("spans"):
                        avg_size = sum(s.get("size", 0) for s in line["spans"]) / len(line["spans"])
                        if avg_size > 12:  # Likely heading
                            # Check if short and title-case
                            if len(text) < 100 and (text.istitle() or text.isupper()):
                                is_heading = True
                                heading_title = text

                    if is_heading:
                        # Save previous section
                        if current_section:
                            current_section["page_end"] = page_num
                            sections.append(current_section)

                        section_num += 1
                        current_section = {
                            "number": section_num,
                            "title": heading_title,
                            "heading_num": heading_num,
                            "content": "",
                            "page_start": page_num,
                            "page_end": page_num
                        }
                    elif current_section:
                        current_section["content"] += text + "\n"

        # Add last section
        if current_section:
            current_section["page_end"] = len(doc) - 1
            sections.append(current_section)

        doc.close()
        return sections

    def write_sections(self, pdf_path: str, output_dir: str = ".") -> list[str]:
        """Parse PDF and write sections to markdown files.

        Returns:
            List of created file paths.
        """
        sections = self.parse(pdf_path)
        output_dir = Path(output_dir).expanduser()
        output_dir.mkdir(parents=True, exist_ok=True)

        created_files = []

        for section in sections:
            # Sanitize filename
            title_slug = re.sub(r'[^\w\s-]', '', section["title"].lower())
            title_slug = re.sub(r'[\s]+', '_', title_slug)[:50]
            filename = f"{section['number']:02d}_{title_slug}.md"

            filepath = output_dir / filename
            with open(filepath, "w") as f:
                f.write(f"# {section['title']}\n\n")
                if section.get("heading_num"):
                    f.write(f"*Section {section['heading_num']}*\n\n")
                f.write(f"*Pages {section['page_start'] + 1}-{section['page_end'] + 1}*\n\n")
                f.write("---\n\n")
                f.write(section["content"])

            created_files.append(str(filepath))

        return created_files


def main():
    parser = argparse.ArgumentParser(description="Find and parse PDFs for academic papers")
    parser.add_argument("doi", nargs="?", help="DOI to find PDF for")
    parser.add_argument("--key", "-k", metavar="KEY", help="Zotero item key to get PDF for")
    parser.add_argument("--download", "-d", metavar="DIR", help="Download PDF to directory")
    parser.add_argument("--batch", "-b", metavar="FILE", help="File with DOIs (one per line)")
    parser.add_argument("--skip-zotero", action="store_true", help="Skip Zotero local check")
    parser.add_argument("--json", "-j", action="store_true", help="Output as JSON")
    parser.add_argument("--parse", "-p", metavar="PDF", help="Parse PDF to sections")
    parser.add_argument("--output-dir", "-o", default=".", help="Output directory for parsed sections")
    parser.add_argument("--parse-after", action="store_true", help="Parse PDF after downloading")

    args = parser.parse_args()

    # Parse PDF mode
    if args.parse:
        parser = PDFParser()
        files = parser.write_sections(args.parse, args.output_dir)
        for f in files:
            print(f"Created: {f}")
        return

    finder = PDFFinder()

    # Zotero key mode
    if args.key:
        result = finder.find_by_key(args.key)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            if result.get("found"):
                print(f"Source: {result['source']}")
                print(f"Path: {result['url']}")
            else:
                print(f"Not found: {args.key}")
        return

    # Find PDF mode
    if not args.doi and not args.batch:
        parser.print_help()
        return

    # Batch mode
    if args.batch:
        with open(args.batch) as f:
            dois = [line.strip() for line in f if line.strip()]

        results = []
        for doi in dois:
            result = finder.find(doi, skip_zotero=args.skip_zotero)
            results.append(result)
            if args.download and result.get("found"):
                finder.download(doi, args.download)
            time.sleep(0.5)

        if args.json:
            print(json.dumps(results, indent=2))
        else:
            found = sum(1 for r in results if r.get("found"))
            print(f"Found: {found}/{len(results)}")
        return

    # Single DOI mode
    result = finder.find(args.doi, skip_zotero=args.skip_zotero)

    if args.download and result.get("found"):
        path = finder.download(args.doi, args.download)
        result["downloaded_to"] = path

        # Parse after download if requested
        if args.parse_after and path:
            parser = PDFParser()
            files = parser.write_sections(path, args.output_dir)
            result["parsed_sections"] = files

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result.get("found"):
            print(f"Source: {result['source']}")
            print(f"URL: {result['url']}")
            if result.get("downloaded_to"):
                print(f"Downloaded: {result['downloaded_to']}")
        else:
            print(f"Not found: {args.doi}")


if __name__ == "__main__":
    main()
