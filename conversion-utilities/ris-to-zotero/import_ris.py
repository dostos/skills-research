#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "httpx>=0.25.0",
# ]
# ///
"""
RIS to Zotero Importer

Import RIS bibliography files into Zotero collections with DOI lookup.

Usage:
    uv run import_ris.py <file.ris> --collection <key> --tag <tag>
"""

import sys
import time
import argparse
from pathlib import Path

# Add zotero skill to path for imports
zotero_skill_path = Path(__file__).parent.parent.parent / "zotero-integration" / "zotero"
sys.path.insert(0, str(zotero_skill_path))
from zotero_api import ZoteroAPI


class RISImporter:
    """Import RIS files to Zotero with DOI enrichment"""

    def __init__(self):
        self.zot = ZoteroAPI()

    def parse_ris(self, filepath: str) -> list[dict]:
        """Parse RIS file and extract entries with DOIs.

        Returns list of dicts with keys: doi, title, authors, year, venue, abstract
        """
        entries = []
        current = {}

        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line.startswith('TY  -'):
                    current = {'type': line[6:].strip()}
                elif line.startswith('TI  -'):
                    current['title'] = line[6:].strip()
                elif line.startswith('AU  -'):
                    if 'authors' not in current:
                        current['authors'] = []
                    current['authors'].append(line[6:].strip())
                elif line.startswith('PY  -'):
                    current['year'] = line[6:].strip()
                elif line.startswith('DO  -'):
                    current['doi'] = line[6:].strip()
                elif line.startswith('JF  -'):
                    current['venue'] = line[6:].strip()
                elif line.startswith('AB  -'):
                    current['abstract'] = line[6:].strip()
                elif line.startswith('ER  -'):
                    if current.get('doi'):
                        entries.append(current)
                    current = {}

        return entries

    def deduplicate(self, entries: list[dict]) -> list[dict]:
        """Remove duplicate entries by DOI"""
        seen = set()
        unique = []
        for e in entries:
            doi = e.get('doi', '').lower()
            if doi and doi not in seen:
                seen.add(doi)
                unique.append(e)
        return unique

    def import_to_zotero(
        self,
        entries: list[dict],
        collection_key: str = None,
        tags: list[str] = None,
        batch_size: int = 50
    ) -> dict:
        """Import entries to Zotero via DOI lookup.

        Args:
            entries: List of parsed RIS entries with DOIs
            collection_key: Zotero collection key to add items to
            tags: List of tags to apply to all items
            batch_size: Number of items before pausing

        Returns:
            Dict with success, failed, skipped counts
        """
        results = {'success': 0, 'failed': 0, 'skipped': 0, 'errors': []}

        # Deduplicate
        unique = self.deduplicate(entries)
        print(f"Importing {len(unique)} unique DOIs...")

        collections = [collection_key] if collection_key else None

        for i, entry in enumerate(unique):
            doi = entry['doi']

            # Progress
            if (i + 1) % 10 == 0:
                print(f"  Progress: {i+1}/{len(unique)} "
                      f"(+{results['success']} -{results['failed']} ={results['skipped']})")

            try:
                key = self.zot.create_item_from_doi(
                    doi,
                    collections=collections,
                    tags=tags
                )
                results['success'] += 1
                time.sleep(0.5)  # Rate limiting

            except Exception as e:
                err = str(e)
                if "unchanged" in err.lower():
                    results['skipped'] += 1
                else:
                    results['failed'] += 1
                    if len(results['errors']) < 10:
                        results['errors'].append({'doi': doi, 'error': err[:100]})

            # Batch pause
            if (i + 1) % batch_size == 0:
                print(f"  Batch {(i+1)//batch_size} complete, pausing...")
                time.sleep(2)

        return results


def main():
    parser = argparse.ArgumentParser(
        description='Import RIS file to Zotero collection'
    )
    parser.add_argument('file', help='Path to RIS file')
    parser.add_argument('--collection', '-c', help='Zotero collection key')
    parser.add_argument('--tag', '-t', action='append', dest='tags',
                        help='Tag to apply (can be repeated)')
    parser.add_argument('--batch-size', '-b', type=int, default=50,
                        help='Items per batch (default: 50)')
    parser.add_argument('--dry-run', '-n', action='store_true',
                        help='Parse only, do not import')

    args = parser.parse_args()

    importer = RISImporter()

    # Parse
    print(f"Parsing {args.file}...")
    entries = importer.parse_ris(args.file)
    unique = importer.deduplicate(entries)
    print(f"Found {len(entries)} entries, {len(unique)} unique DOIs")

    if args.dry_run:
        print("\nDry run - not importing")
        print("\nFirst 5 entries:")
        for e in unique[:5]:
            print(f"  - {e.get('doi')}: {e.get('title', 'No title')[:60]}...")
        return

    # Import
    print(f"\nImporting to Zotero...")
    if args.collection:
        print(f"  Collection: {args.collection}")
    if args.tags:
        print(f"  Tags: {', '.join(args.tags)}")

    results = importer.import_to_zotero(
        entries,
        collection_key=args.collection,
        tags=args.tags,
        batch_size=args.batch_size
    )

    # Summary
    print("\n" + "=" * 50)
    print("IMPORT COMPLETE")
    print("=" * 50)
    print(f"  Added:    {results['success']}")
    print(f"  Failed:   {results['failed']}")
    print(f"  Existing: {results['skipped']}")

    if results['errors']:
        print(f"\nFirst {len(results['errors'])} errors:")
        for err in results['errors']:
            print(f"  - {err['doi']}: {err['error']}")


if __name__ == "__main__":
    main()
