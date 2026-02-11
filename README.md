# Research Skills for Claude Code

Academic research automation skills for [Claude Code CLI](https://claude.com/claude-code), organized by workflow stage. These skills help you manage your research library, find papers, fetch metadata, and organize citations.

## Skills by Category

### 🔵 Zotero Integration
Core library management for your personal research database

- **[zotero](zotero-integration/zotero/)** - Search, add, update items via Web API and local database
  - Search library: `/zotero search "machine learning"`
  - Add by DOI: `/zotero add-doi "10.1145/1234567"`
  - Export: `/zotero export bibtex`

- **[zotero-bibtex](zotero-integration/zotero-bibtex/)** - Extract BibTeX entries from local Zotero database
  - By collection: `/zotero-bibtex --collection "My Research"`
  - By DOI: `/zotero-bibtex --doi "10.1145/1234567"`
  - Export to file: `/zotero-bibtex --collection "SLR 2026" --out references.bib`

### 🔍 Literature Search
Find papers, PDFs, citations, and metadata across multiple sources

- **[pdf-finder](literature-search/pdf-finder/)** - Multi-source PDF locator (Zotero → Unpaywall → Semantic Scholar → arXiv)
  - Find: `/pdf-finder "10.1145/3706598"`
  - Download: `/pdf-finder "10.1145/3706598" --download ~/Papers`
  - Batch: `/pdf-finder --batch dois.txt --download ~/Papers`

- **[abstract-fetcher](literature-search/abstract-fetcher/)** - Abstract retrieval (Semantic Scholar → OpenAlex → Web Search)
  - Fetch: `/abstract-fetcher fetch "10.1145/1234567"`
  - Batch: `/abstract-fetcher batch input.json output.json`

- **[citationchaser](literature-search/citationchaser/)** - Forward/backward citation chasing via Lens.org (source: [nealhaddaway/citationchaser](https://github.com/nealhaddaway/citationchaser))
  - Backward: `/citationchaser backward "10.1145/3706598"`
  - Forward: `/citationchaser forward "10.1145/3706598"`
  - Export: `/citationchaser forward "10.1145/3706598" --export citations.ris`

- **[citation-verifier](literature-search/citation-verifier/)** - Verify BibTeX citations against DOI/CrossRef metadata
  - Verify: `/citation-verifier references.bib`
  - Auto-fix: `/citation-verifier references.bib --fix all --out fixed.bib`
  - Report: `/citation-verifier references.bib --out report.json`

### 🔄 Conversion Utilities
Format conversion and data import/export

- **[ris-to-zotero](conversion-utilities/ris-to-zotero/)** - Import RIS bibliography files with DOI enrichment
  - Import: `/ris-to-zotero results.ris --collection COLLECTION_KEY`
  - With tags: `/ris-to-zotero results.ris --tag "needs-screening" --tag "2026"`

## Quick Start

### 1. Install Claude Code

If not already installed:

```bash
# macOS
brew install anthropic/brew/claude-code

# Linux/Windows - see https://github.com/anthropics/claude-code
```

### 2. Clone skills repository

```bash
cd ~/.claude/skills/
git clone https://github.com/dostos/skills-research
cd skills-research
```

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

Or install on a per-skill basis:

```bash
# For specific skill (uses uv)
cd zotero-integration/zotero
uv run zotero_api.py --help
```

### 4. Configure credentials

Only **Zotero integration** and **Unpaywall** require configuration:

#### Option A: Environment variables (recommended)

```bash
export ZOTERO_USER_ID="your_id_here"
export ZOTERO_API_KEY="your_key_here"
export UNPAYWALL_EMAIL="your-email@example.com"
```

#### Option B: .env files

```bash
# Zotero
cd zotero-integration/zotero
cp .env.example .env
nano .env  # Add credentials

# PDF Finder (Unpaywall)
cd ../../literature-search/pdf-finder
cp .env.example .env
nano .env  # Add email
```

#### Get Zotero Credentials

1. Visit https://www.zotero.org/settings/keys
2. Create a new API key with "Library Access" permission
3. Copy your User ID and API Key to `.env` or environment

### 5. Verify installation

```bash
# Launch Claude Code
claude

# In Claude Code session, try:
/zotero collections
/abstract-fetcher fetch "10.1145/3706598"
/citation-verifier --help
```

## Common Workflows

### 📚 Systematic Literature Review

Complete workflow for building a systematic review:

```bash
# 1. Find seed papers and chase citations
/citationchaser backward "10.1145/seed-paper"
/citationchaser backward "10.1145/seed-paper-2" --export citations.ris

# 2. Import results to Zotero for screening
/ris-to-zotero citations.ris --collection "SLR 2026" --tag "needs-screening"

# 3. Fetch missing abstracts for faster screening
/abstract-fetcher batch dois.json abstracts.json

# 4. Find full-text PDFs
/pdf-finder --batch dois.txt --download ~/Papers/SLR2026

# 5. Generate final bibliography in BibTeX
/zotero-bibtex --collection "SLR 2026" --out references.bib

# 6. Verify citations before submission
/citation-verifier references.bib --out verification.json
/citation-verifier references.bib --fix all --out final_references.bib
```

### 🔗 Quick Citation Management

```bash
# Add paper from DOI
/zotero add-doi "10.1145/3706598" --collection "Active Research"

# Export collection as BibTeX
/zotero-bibtex --collection "Active Research" --out refs.bib

# Verify before submitting paper
/citation-verifier refs.bib --fix all --out refs_fixed.bib
```

### 🎯 Finding Missing PDFs

```bash
# Check what you have in Zotero
/zotero search "machine learning"

# Find missing PDFs for papers
/pdf-finder "10.1145/3706598"
/pdf-finder "10.1145/3706598" --download ~/Papers

# Batch process (e.g., from a search)
echo "10.1145/3706598
10.1145/3145816
10.1145/3714033" > dois.txt

/pdf-finder --batch dois.txt --download ~/Papers
```

## Configuration

### Environment Variables

All optional if you use `.env` files or `~/.zshrc`:

```bash
# Zotero (required for zotero* and ris-to-zotero skills)
ZOTERO_USER_ID=your_numerical_id
ZOTERO_API_KEY=your_api_key

# Unpaywall (optional, for pdf-finder)
UNPAYWALL_EMAIL=your-email@example.com

# Optional paths
ZOTERO_DB_PATH=~/.Zotero/zotero.sqlite  # Non-standard location
```

### Loading from ~/.zshrc

All skills will try to load credentials from `~/.zshrc` if environment variables are not set:

```bash
# Add to ~/.zshrc
export ZOTERO_USER_ID="your_id"
export ZOTERO_API_KEY="your_key"
export UNPAYWALL_EMAIL="your-email@example.com"

source ~/.zshrc  # Reload
```

## Documentation

Detailed documentation for each skill:

- **[Zotero Integration](zotero-integration/README.md)** - Setup and usage guide
- **[Literature Search](literature-search/README.md)** - Multi-source search workflows
- **[Conversion Utilities](conversion-utilities/README.md)** - Format conversion tools

## Requirements

- **Python** 3.8+
- **Claude Code CLI** - Latest version recommended
- **Zotero desktop app** - Optional, for faster local database access
- **pip** - For installing Python dependencies

## Dependencies

Core dependencies (install with `pip install -r requirements.txt`):

- `httpx>=0.25.0` - HTTP client
- `requests>=2.31.0` - Alternative HTTP client

Optional:

- `pymupdf>=1.24.0` - PDF parsing for pdf-finder section extraction
- `pandas>=2.0.0` - For advanced data processing

## Troubleshooting

### API Errors

**"Zotero API key invalid"**
- Verify key at https://www.zotero.org/settings/keys
- Check that key has "Library Access" permission
- Make sure `.env` file is in correct directory

**"DOI not found"**
- Not all papers have CrossRef metadata
- Try searching directly in Zotero instead
- Check DOI format: `10.1145/3706598` (not URL)

### Import Errors

**"ModuleNotFoundError: No module named 'httpx'"**
- Run: `pip install -r requirements.txt`
- Or install specific skill: `cd zotero-integration/zotero && uv run zotero_api.py`

**"Zotero database not found"**
- Ensure Zotero desktop app is installed
- Check database path: `~/Zotero/zotero.sqlite`
- Set custom path in `.env`: `ZOTERO_DB_PATH=/path/to/zotero.sqlite`

### Permissions

**"Permission denied" when accessing Zotero database**
- Zotero database is read-only (by design)
- Close Zotero app if experiencing lock issues
- For writes, use Web API instead of local database

## Contributing

Contributions welcome! Please ensure:

- ✅ No hardcoded credentials or personal paths
- ✅ Include `.env.example` for any required configuration
- ✅ Add usage examples to skill.md
- ✅ Test on a clean system before submitting PR

## License

[MIT License](LICENSE) - See LICENSE file for details

## Citation

If you use these skills in your research, please cite:

```bibtex
@software{skills_research_2026,
  title = {Research Skills for Claude Code},
  author = {Contributors},
  year = {2026},
  url = {https://github.com/dostos/skills-research}
}
```

## Support

- 📖 Read individual skill READMEs for detailed documentation
- 🐛 Report issues at https://github.com/dostos/skills-research/issues
- 💬 Questions? Check troubleshooting section above

## Related Projects

- **[Claude Code CLI](https://github.com/anthropics/claude-code)** - Main CLI tool
- **[Zotero](https://www.zotero.org/)** - Reference management
- **[Lens.org](https://www.lens.org/)** - Citation tracking
- **[Unpaywall](https://unpaywall.org/)** - Open access locator
- **[Semantic Scholar](https://www.semanticscholar.org/)** - AI-powered research paper search

## Acknowledgments

Built with ❤️ for academic researchers using [Claude Code](https://claude.com/claude-code) by Anthropic.

Integrates with:
- Zotero API
- CrossRef API
- Unpaywall API
- Semantic Scholar API
- OpenAlex API
- Lens.org citation tracking
- arXiv preprint server
