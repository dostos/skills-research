#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "requests>=2.31.0",
# ]
# ///
"""
Abstract Fetcher - Multi-source abstract retrieval with cascading fallback.

Sources (in order of preference):
1. Semantic Scholar API
2. OpenAlex API
3. Web Search (requires Claude Code WebSearch tool)

Usage:
    uv run ~/.claude/skills/abstract-fetcher/abstract_fetcher.py fetch <doi>
    uv run ~/.claude/skills/abstract-fetcher/abstract_fetcher.py batch <input.json> <output.json>
    uv run ~/.claude/skills/abstract-fetcher/abstract_fetcher.py status <file.json>
"""

import json
import time
import sys
import re
from typing import Optional, Dict, Any, List, Tuple
from urllib.parse import quote

import requests


class AbstractFetcher:
    """Multi-source abstract fetcher with cascading fallback."""

    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.ss_delay = 0.5  # Semantic Scholar rate limit
        self.oa_delay = 0.1  # OpenAlex rate limit
        self.last_ss_request = 0
        self.last_oa_request = 0

        # Statistics
        self.stats = {
            "semantic_scholar": 0,
            "openalex": 0,
            "web_search": 0,
            "not_found": 0
        }

    def _log(self, msg: str):
        if self.verbose:
            print(f"  [AbstractFetcher] {msg}")

    def _rate_limit_ss(self):
        """Apply Semantic Scholar rate limiting."""
        elapsed = time.time() - self.last_ss_request
        if elapsed < self.ss_delay:
            time.sleep(self.ss_delay - elapsed)
        self.last_ss_request = time.time()

    def _rate_limit_oa(self):
        """Apply OpenAlex rate limiting."""
        elapsed = time.time() - self.last_oa_request
        if elapsed < self.oa_delay:
            time.sleep(self.oa_delay - elapsed)
        self.last_oa_request = time.time()

    def fetch_semantic_scholar(self, doi: str) -> Optional[str]:
        """Fetch abstract from Semantic Scholar API."""
        self._rate_limit_ss()

        url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}?fields=abstract"
        headers = {"Accept": "application/json"}

        try:
            response = requests.get(url, headers=headers, timeout=10)

            if response.status_code == 429:
                self._log("Rate limited by Semantic Scholar, waiting 60s...")
                time.sleep(60)
                response = requests.get(url, headers=headers, timeout=10)

            if response.status_code == 200:
                data = response.json()
                abstract = data.get("abstract")
                if abstract:
                    self._log(f"Found in Semantic Scholar")
                    return abstract

        except Exception as e:
            self._log(f"Semantic Scholar error: {e}")

        return None

    def fetch_openalex(self, doi: str) -> Optional[str]:
        """Fetch abstract from OpenAlex API."""
        self._rate_limit_oa()

        url = f"https://api.openalex.org/works/https://doi.org/{doi}"
        headers = {
            "Accept": "application/json",
            "User-Agent": "AbstractFetcher/1.0 (mailto:research@example.com)"
        }

        try:
            response = requests.get(url, headers=headers, timeout=10)

            if response.status_code == 200:
                data = response.json()
                abstract_inverted = data.get("abstract_inverted_index")

                if abstract_inverted:
                    # Reconstruct abstract from inverted index
                    word_positions = []
                    for word, positions in abstract_inverted.items():
                        for pos in positions:
                            word_positions.append((pos, word))
                    word_positions.sort()
                    abstract = " ".join(word for _, word in word_positions)
                    self._log(f"Found in OpenAlex")
                    return abstract

        except Exception as e:
            self._log(f"OpenAlex error: {e}")

        return None

    def fetch_web_search(self, doi: str, title: Optional[str] = None) -> Optional[str]:
        """
        Fetch abstract via web search.

        Note: This requires Claude Code's WebSearch tool to be available.
        When run standalone, this method returns None.
        """
        # Web search is handled by Claude Code's WebSearch tool
        # This is a placeholder for integration
        self._log("Web search requires Claude Code WebSearch tool")
        return None

    def fetch(self, doi: str, title: Optional[str] = None) -> Optional[Dict[str, str]]:
        """
        Fetch abstract from multiple sources with fallback.

        Args:
            doi: Digital Object Identifier
            title: Optional paper title for web search fallback

        Returns:
            Dict with 'abstract' and 'source' keys, or None if not found
        """
        if not doi:
            return None

        # Clean DOI
        doi = doi.strip()
        if doi.startswith("https://doi.org/"):
            doi = doi[16:]
        elif doi.startswith("http://doi.org/"):
            doi = doi[15:]

        # Try Semantic Scholar first
        abstract = self.fetch_semantic_scholar(doi)
        if abstract:
            self.stats["semantic_scholar"] += 1
            return {"abstract": abstract, "source": "semantic_scholar"}

        # Try OpenAlex
        abstract = self.fetch_openalex(doi)
        if abstract:
            self.stats["openalex"] += 1
            return {"abstract": abstract, "source": "openalex"}

        # Try web search (if available)
        abstract = self.fetch_web_search(doi, title)
        if abstract:
            self.stats["web_search"] += 1
            return {"abstract": abstract, "source": "web_search"}

        self.stats["not_found"] += 1
        return None

    def fetch_batch(
        self,
        papers: List[Tuple[str, str]],
        progress_interval: int = 50
    ) -> Dict[str, Dict[str, str]]:
        """
        Fetch abstracts for a batch of papers.

        Args:
            papers: List of (zotero_key, doi) tuples
            progress_interval: Print progress every N papers

        Returns:
            Dict mapping zotero_key to abstract info
        """
        results = {}

        for i, (key, doi) in enumerate(papers):
            if i > 0 and i % progress_interval == 0:
                success = sum(v for k, v in self.stats.items() if k != "not_found")
                print(f"  Progress: {i}/{len(papers)} (found: {success})")

            result = self.fetch(doi)
            if result:
                results[key] = result

        return results

    def print_stats(self):
        """Print fetch statistics."""
        total = sum(self.stats.values())
        found = total - self.stats["not_found"]

        print(f"\nFetch Statistics:")
        print(f"  Total attempted: {total}")
        print(f"  Found: {found} ({100*found/total:.1f}% if total else 0)")
        print(f"    Semantic Scholar: {self.stats['semantic_scholar']}")
        print(f"    OpenAlex: {self.stats['openalex']}")
        print(f"    Web Search: {self.stats['web_search']}")
        print(f"  Not found: {self.stats['not_found']}")


def cmd_fetch(args: List[str]):
    """Fetch single abstract by DOI."""
    if not args:
        print("Usage: abstract_fetcher.py fetch <doi>")
        return

    doi = args[0]
    title = args[1] if len(args) > 1 else None

    fetcher = AbstractFetcher(verbose=True)
    result = fetcher.fetch(doi, title)

    if result:
        print(f"\nAbstract ({result['source']}):")
        print(result["abstract"])
    else:
        print("\nNo abstract found in any source.")


def cmd_batch(args: List[str]):
    """Process batch of papers."""
    if len(args) < 2:
        print("Usage: abstract_fetcher.py batch <input.json> <output.json>")
        return

    input_file = args[0]
    output_file = args[1]

    # Load input
    with open(input_file) as f:
        data = json.load(f)

    # Parse input format
    papers = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, list) and len(item) >= 2:
                papers.append((item[0], item[1]))
            elif isinstance(item, dict):
                papers.append((item.get("key"), item.get("doi")))

    print(f"Processing {len(papers)} papers...")

    # Fetch
    fetcher = AbstractFetcher(verbose=False)
    results = fetcher.fetch_batch(papers)

    # Merge with existing output if exists
    try:
        with open(output_file) as f:
            existing = json.load(f)
        results = {**existing, **results}
    except FileNotFoundError:
        pass

    # Save
    with open(output_file, "w") as f:
        json.dump(results, f, indent=2)

    fetcher.print_stats()
    print(f"\nSaved to {output_file}")
    print(f"Total in output: {len(results)}")


def cmd_status(args: List[str]):
    """Show coverage statistics for a fetched abstracts file."""
    if not args:
        print("Usage: abstract_fetcher.py status <file.json>")
        return

    with open(args[0]) as f:
        data = json.load(f)

    sources = {}
    for key, info in data.items():
        source = info.get("source", "unknown")
        sources[source] = sources.get(source, 0) + 1

    print(f"Total abstracts: {len(data)}")
    print(f"\nBy source:")
    for source, count in sorted(sources.items(), key=lambda x: -x[1]):
        print(f"  {source}: {count}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return

    cmd = sys.argv[1]
    args = sys.argv[2:]

    commands = {
        "fetch": cmd_fetch,
        "batch": cmd_batch,
        "status": cmd_status,
    }

    if cmd in commands:
        commands[cmd](args)
    else:
        print(f"Unknown command: {cmd}")
        print(f"Available: {', '.join(commands.keys())}")


if __name__ == "__main__":
    main()
