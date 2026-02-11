# Conversion Utilities

Tools for converting between bibliography formats and importing data into Zotero.

## Skills in This Group

### ris-to-zotero
Import RIS bibliography files into Zotero with automatic DOI enrichment.

**Features:**
- Import RIS files exported from any academic database
- Automatic DOI lookup for incomplete entries
- Deduplication by DOI
- Add items to specific collections
- Tag items automatically
- Batch processing with rate limiting

**Best for:**
- Importing search results from PubMed, IEEE Xplore, Semantic Scholar, etc.
- Combining citation chase results with your library
- Building collections from exported bibliographies

## Setup

```bash
cd ~/.claude/skills/skills-research/conversion-utilities/ris-to-zotero/

# Configure Zotero credentials
cp .env.example .env
nano .env  # Set ZOTERO_USER_ID and ZOTERO_API_KEY
```

### Required Credentials

```
ZOTERO_USER_ID=your_numeric_id
ZOTERO_API_KEY=your_api_key
```

Get these from https://www.zotero.org/settings/keys

## Common Workflows

### Import from Academic Database

Most academic databases (PubMed, IEEE Xplore, Web of Science, Scopus, etc.) support RIS export:

1. **Search database** for papers
2. **Export selected results as RIS**
3. **Import to Zotero**:
   ```bash
   /ris-to-zotero results.ris --collection COLLECTION_KEY --tag "database-name"
   ```

### Combine Citation Chase Results

Perfect workflow with citationchaser skill:

```bash
# 1. Chase citations from seed paper
/citationchaser backward "10.1145/seed-paper" --export results.ris
/citationchaser forward "10.1145/seed-paper" --export more_results.ris

# 2. Import to Zotero collection for screening
/ris-to-zotero results.ris --collection "SLR-2026" --tag "needs-screening"
/ris-to-zotero more_results.ris --collection "SLR-2026" --tag "needs-screening"
```

### Systematic Review Workflow

```bash
# 1. Start with known papers and chase citations
/citationchaser backward "10.1145/paper1" --export refs1.ris
/citationchaser backward "10.1145/paper2" --export refs2.ris

# Combine RIS files
cat refs1.ris refs2.ris > all_refs.ris

# 2. Import to Zotero for screening
/ris-to-zotero all_refs.ris \
  --collection "SLR-2026" \
  --tag "snowball-search" \
  --tag "2026"

# 3. In Zotero: Screen titles/abstracts
# 4. Tag accepted papers with "accepted"

# 5. Export final bibliography for PDF finding
/zotero search "tag:accepted"

# 6. Find PDFs
/pdf-finder --batch accepted_dois.txt --download ~/Papers/SLR-2026
```

## Command Reference

### Basic Import

```bash
# Simple import
/ris-to-zotero file.ris

# Import to collection
/ris-to-zotero file.ris --collection COLLECTION_KEY

# Add tags
/ris-to-zotero file.ris --tag "tag1" --tag "tag2"

# Combined
/ris-to-zotero file.ris \
  --collection KEY \
  --tag "database-search" \
  --tag "2026"
```

### Batch Processing

```bash
# Control batch size (pauses between batches)
/ris-to-zotero large_file.ris --batch-size 25

# Large file import (pauses every 25 items)
/ris-to-zotero doi_list_1000.ris \
  --collection "SLR-2026" \
  --batch-size 50 \
  --tag "needs-review"
```

## RIS File Format

RIS is a standard bibliography format used by:
- PubMed
- IEEE Xplore
- Web of Science
- Scopus
- Google Scholar
- arXiv (via Semantic Scholar export)
- Lens.org
- Most academic search engines

### RIS Structure

```
TY  - JOUR                    # Item type (JOUR, CONF, BOOK, etc.)
ID  - PMID:12345678           # External ID (optional)
TI  - Paper Title Here        # Title
AU  - Smith, John             # Author (repeat for multiple)
AU  - Doe, Jane
PY  - 2023                     # Publication year
JF  - Journal Name            # Journal (JOUR) or booktitle (CONF)
VL  - 42                       # Volume
IS  - 3                        # Issue
SP  - 123                      # Start page
EP  - 145                      # End page
DO  - 10.1145/3706598         # DOI
PB  - Publisher               # Publisher
AB  - Paper abstract goes     # Abstract
     here across multiple
     lines...
UR  - https://example.com     # URL
ER  -                         # End of record
```

### Common Item Types

- `JOUR` - Journal article
- `CONF` - Conference paper
- `BOOK` - Book
- `CHAP` - Book chapter
- `THES` - Thesis
- `RPRT` - Report
- `RPRT` - Report
- `PREPRINT` - Preprint (arXiv, etc.)

## Collection Keys

To find your collection keys in Zotero:

1. Go to Zotero app
2. Right-click collection → Get Share Link
3. URL contains key: `https://www.zotero.org/groups/GROUPID/GROUPNAME/collections/XXXXXXXX`
4. Use `XXXXXXXX` as COLLECTION_KEY

Or:

```bash
# List all collections
/zotero collections
```

## Performance

Import speed depends on:
- Number of items (~1-2 sec per item average)
- DOI lookup (~1-2 sec per item with DOI enrichment)
- Network speed

**Example timings:**
- 50 items: ~1-2 minutes
- 100 items: ~2-4 minutes
- 500 items: ~10-20 minutes (with pauses)

Use `--batch-size` to control pauses between batches.

## Output Format

Skill returns import statistics:

```
Importing 42 unique DOIs...
✓ Success: 38 items imported
✗ Failed: 2 items (duplicate DOI)
⊘ Skipped: 2 items (no DOI found)

Added to collection: SLR-2026
Tagged with: needs-screening, 2026
```

## Troubleshooting

### "Invalid collection key"
- Collection key must be valid Zotero key
- Get key from collection properties in Zotero
- Check key format: alphanumeric, no spaces

### "API key invalid"
- Verify at https://zotero.org/settings/keys
- Key should have "Library Access" permission
- Check `.env` file is in correct directory

### "No items found in RIS file"
- RIS file may be corrupted or in wrong format
- Try exporting from source again
- Check file is valid RIS (should have ER - delimiters)

### "Some items failed to import"
- Check detailed error message
- Common issue: Duplicate DOI (already in Zotero)
- Duplicate items are skipped (not added twice)

### Performance Issues

**Slow imports:**
- Network connection affects DOI lookup speed
- Use `--batch-size` to control pausing
- Can stop and resume (deduplication prevents duplicates)

**Out of memory:**
- For files with 5000+ items, process in chunks
- Split RIS file and import separately

## Tips & Best Practices

1. **Tag strategically** - Use tags to track import source
2. **Use collections** - Organize imports by project
3. **Verify imports** - Check Zotero after import
4. **Keep RIS files** - Source files useful for audit trail
5. **Combine with citation-chaser** - Creates complete workflows

## Integration with Other Skills

**Combined workflow example:**

```bash
# 1. Find papers (literature search skills)
/citationchaser backward "10.1145/seed"

# 2. Import to Zotero (this skill)
/ris-to-zotero results.ris --collection "Project" --tag "needs-screening"

# 3. Fetch abstracts for screening (abstract-fetcher)
/abstract-fetcher batch dois.json abstracts.json

# 4. Find PDFs (pdf-finder)
/pdf-finder --batch accepted_dois.txt --download ~/Papers

# 5. Verify final references (citation-verifier)
/zotero-bibtex --collection "Project" --out refs.bib
/citation-verifier refs.bib --fix all --out refs_final.bib
```

## Related Skills

- **[citationchaser](../literature-search/citationchaser/)** - Export results for import
- **[pdf-finder](../literature-search/pdf-finder/)** - Find PDFs for imported items
- **[zotero](../zotero-integration/zotero/)** - Manage your library
- **[zotero-bibtex](../zotero-integration/zotero-bibtex/)** - Export for final bibliography

## Next Steps

- Read main [README](../README.md) for complete workflows
- Check [Literature Search](../literature-search/README.md) for finding papers
- See [Zotero Integration](../zotero-integration/README.md) for library management
