# Zotero Integration Skills

Core skills for managing your Zotero research library.

## Skills in This Group

### 1. zotero
Direct HTTP API access to your Zotero library (both Web API and local database).

**Key Features:**
- Search items by title, author, keywords
- Get items, collections, tags
- Add items from DOI (CrossRef lookup)
- Export in multiple formats (BibTeX, RIS, CSL-JSON)
- Direct access to local SQLite database (faster)

**Best for:**
- Searching your library
- Adding papers from DOI
- Exporting collections

**Setup:**
```bash
cd zotero/
cp .env.example .env
nano .env  # Add ZOTERO_USER_ID and ZOTERO_API_KEY
```

### 2. zotero-bibtex
Fast BibTeX extraction directly from local Zotero database (SQLite).

**Key Features:**
- No API calls needed (works offline)
- Much faster than Web API
- Search by DOI, title, or collection
- Export formatted BibTeX entries
- Generate citation keys automatically

**Best for:**
- Exporting collections to LaTeX/Markdown
- Quick BibTeX lookups
- Offline use

**Setup:**
```bash
cd zotero-bibtex/
cp .env.example .env
# Optional: Set ZOTERO_DB_PATH if non-standard location
```

## Getting Zotero Credentials

1. Go to https://www.zotero.org/settings/keys
2. Click "Create New API Key"
3. Set permissions: Check "Library Access"
4. Generate and copy the key
5. Find your User ID in account settings (numeric ID)

## Configuration

### Via .env files (recommended)

**zotero/.env:**
```
ZOTERO_USER_ID=12345678
ZOTERO_API_KEY=abcdefghijklmnopqrstuvwxyz
```

**zotero-bibtex/.env:**
```
# Optional - defaults to ~/Zotero/zotero.sqlite
# ZOTERO_DB_PATH=~/.Zotero/zotero.sqlite
```

### Via environment variables

```bash
export ZOTERO_USER_ID="12345678"
export ZOTERO_API_KEY="your_api_key_here"
```

### Via ~/.zshrc

```bash
# Add to ~/.zshrc
export ZOTERO_USER_ID="12345678"
export ZOTERO_API_KEY="your_api_key_here"

source ~/.zshrc
```

## Common Commands

### Search your library
```bash
/zotero search "machine learning"
/zotero search "Smith, 2020"
```

### Get recent items
```bash
/zotero items 10      # Last 10 items
/zotero collections   # List collections
```

### Add paper from DOI
```bash
/zotero add-doi "10.1145/3706598"
/zotero add-doi "10.1145/3706598" --collection COLLECTION_KEY
/zotero add-doi "10.1145/3706598" --tag "read" --tag "important"
```

### Export collection
```bash
/zotero-bibtex --collection "My Research"
/zotero-bibtex --collection "Active Papers" --out refs.bib
/zotero-bibtex --doi "10.1145/3706598"
/zotero-bibtex --search "neural networks" --limit 50
```

### Export via Web API
```bash
/zotero export bibtex  # All top-level items
/zotero export ris
/zotero export csljson
```

## Performance Comparison

| Operation | zotero (Web API) | zotero-bibtex (SQLite) |
|-----------|-----------------|----------------------|
| Search | 1-2s | <100ms |
| Export collection | 2-5s | <500ms |
| Add from DOI | 5-10s | N/A |
| Network required | Yes | No |
| Requires Web API key | Yes | No |
| Requires Zotero app | No | Yes |

## Workflow Examples

### Setup New Machine

```bash
cd ~/.claude/skills/skills-research/zotero-integration/zotero
cp .env.example .env

# Edit .env with credentials from https://zotero.org/settings/keys
nano .env

# Test
/zotero collections
```

### Export Collection for Paper

```bash
# Find your collection key
/zotero collections

# Export as BibTeX
/zotero-bibtex --collection "Current Project" --out references.bib

# Verify before submitting (using citation-verifier skill)
/citation-verifier references.bib --fix all --out references_fixed.bib
```

### Add Papers from Search

```bash
# Search database for DOI
/zotero search "deep learning transformers"

# Get DOI from each result, then add:
/zotero add-doi "10.1145/3706598" --collection "Deep Learning"
/zotero add-doi "10.1145/3714033" --collection "Deep Learning"
```

## Troubleshooting

### "API key invalid"
- Verify at https://zotero.org/settings/keys
- Key should have "Library Access" permission
- Copy exact string, no extra spaces

### "User ID not found"
- Check account settings at https://zotero.org/settings/account
- Use the numeric ID shown in account info
- Not the same as username

### "Zotero database not found"
- Zotero app must be installed
- Check path: `~/Zotero/zotero.sqlite` (macOS/Linux)
- Or set custom path: `ZOTERO_DB_PATH=/path/to/zotero.sqlite`

### SQLite database locked
- Close Zotero app if experiencing lock issues
- Database is opened in read-only mode by design
- Restart Zotero if needed

## Tips & Best Practices

1. **Use local database when possible** - zotero-bibtex is 10-100x faster
2. **Keep credentials secure** - Never commit `.env` files
3. **Use collections** - Organize by project in Zotero
4. **Batch operations** - Use with other skills for workflows
5. **Verify exports** - Use citation-verifier before submission

## Next Steps

- Read [main README](../README.md) for other skills
- Check [literature search skills](../literature-search/README.md) to find PDFs and abstracts
- Use [citation-verifier](../literature-search/citation-verifier/) to validate exports
