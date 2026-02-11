# System-Level Environment Configuration

## Overview

This repository supports a **system-level .env file** approach for managing credentials:

- **Central location**: `~/.env` (your home directory)
- **Loaded by**: `~/.zshrc` via `set -o allexport`
- **Scope**: Available globally to all shell commands and scripts
- **Security**: File permissions set to `600` (user read/write only)
- **Optional override**: Individual skill `.env` files can override system settings

## Setup Instructions

### 1. Create System-Level `~/.env` File

```bash
cat > ~/.env << 'EOF'
# Research Skills - Zotero Integration
ZOTERO_USER_ID=your_user_id_here
ZOTERO_API_KEY=your_api_key_here
ZOTERO_DB_PATH=~/Zotero/zotero.sqlite

# Research Skills - Literature Search
UNPAYWALL_EMAIL=your-email@example.com

# Your API Keys
OPENAI_API_KEY=your_openai_key_here
PERPLEXITY_API_KEY=your_perplexity_key_here
GOOGLE_API_KEY=your_google_key_here
GROQ_API_KEY=your_groq_key_here
EOF
```

### 2. Secure the File

```bash
chmod 600 ~/.env
```

This ensures only you can read/write the file (permissions: `-rw-------`)

### 3. Update `~/.zshrc` to Load It

Add the following section to `~/.zshrc` (after line 88 "User configuration"):

```bash
# =============================================================================
# Load system-wide environment variables from ~/.env (MUST be before other config)
# Using 'set -o allexport' ensures all assignments become exports
# =============================================================================
if [ -f ~/.env ]; then
    set -o allexport
    source ~/.env
    set +o allexport
fi
```

### 4. Reload Shell

```bash
source ~/.zshrc
```

### 5. Verify

```bash
echo $ZOTERO_USER_ID
echo $ZOTERO_API_KEY
```

## How It Works

### Loading Mechanism

```mermaid
graph LR
    A["~/.env file<br/>(system-level)"] -->|source| B["~/.zshrc<br/>(loader)"]
    B -->|exports| C["Shell Environment<br/>(available to all processes)"]
    C -->|read via| D["Research Skills<br/>(os.environ.get)"]
    C -->|read via| E["Other CLI Tools"]
```

### `set -o allexport` Behavior

When `set -o allexport` is enabled:
- Every variable assignment becomes an export
- `VAR=value` automatically becomes `export VAR=value`
- All variables are available to child processes

This means the skills can simply use:
```python
user_id = os.environ.get('ZOTERO_USER_ID')
api_key = os.environ.get('ZOTERO_API_KEY')
```

## Credential Hierarchy

Skills check credentials in this order:

1. **Skill-specific .env** (e.g., `~/.claude/skills/skills-research/zotero-integration/zotero/.env`)
2. **System-level environment** (from `~/.env` via `~/.zshrc`)
3. **Error**: If not found, fail with clear error message

### Example: Skill-Specific Override

Create `~/.claude/skills/skills-research/zotero-integration/zotero/.env` to override system settings:

```bash
# This will take precedence over ~/.env
ZOTERO_USER_ID=different_user_id
ZOTERO_API_KEY=different_api_key
```

## Security Best Practices

✅ **DO:**
- Set `chmod 600 ~/.env` (user-only read/write)
- Keep `~/.env` in `.gitignore` at project level (already done)
- Never commit `.env` files to version control
- Use strong, unique API keys
- Rotate keys regularly
- Use environment-specific keys (dev/staging/prod)

❌ **DON'T:**
- Share `~/.env` files via email or messaging
- Commit `~/.env` to git (even accidentally)
- Set permissions to `644` or `644` (world-readable)
- Hardcode credentials in shell history
- Print credentials to console logs
- Store credentials in multiple places

## Troubleshooting

### Variables not loading?

Check if `~/.env` exists and is sourced:

```bash
# Verify file exists
ls -la ~/.env

# Verify it's sourced in .zshrc
grep -A 5 "set -o allexport" ~/.zshrc

# Test loading manually
source ~/.env && echo "Loaded: $ZOTERO_USER_ID"
```

### Permission denied on ~/.env?

Fix permissions:

```bash
chmod 600 ~/.env
ls -la ~/.env  # Should show: -rw------- (600)
```

### Skills not finding credentials?

Check environment is set:

```bash
# Start a fresh shell
zsh

# Verify variables are exported
env | grep ZOTERO
env | grep OPENAI
```

### Credentials appear in shell history?

The `set -o allexport` method prevents this by loading variables instead of exporting them in `.zshrc` itself. Variables are read from the file, not typed in shell.

## Claude Code CLI Integration

When using Claude Code CLI:

1. The CLI sources `~/.zshrc` before running skills
2. All variables from `~/.env` are available to skills
3. Skills read via `os.environ.get()` (Python)

Example:
```bash
# In Claude Code CLI
> /zotero search "machine learning"

# This works because:
# 1. CLI sources ~/.zshrc
# 2. ~/.zshrc loads ~/.env
# 3. zotero skill reads ZOTERO_USER_ID from environment
```

## Standalone Python Usage

Running skills directly (outside Claude Code CLI):

```bash
# Manually ensure ~/.env is loaded
source ~/.env

# Then run the skill
python3 ~/.claude/skills/skills-research/zotero-integration/zotero/zotero_api.py search "topic"
```

Or create a wrapper:

```bash
#!/bin/bash
# ~/.local/bin/zotero-wrapper

set -o allexport
source ~/.env
set +o allexport

python3 ~/.claude/skills/skills-research/zotero-integration/zotero/zotero_api.py "$@"
```

## Removing Old Credential Exports

If you had credentials in `~/.zshrc` before (lines like `export ZOTERO_API_KEY="..."`):

1. Delete them from `~/.zshrc`
2. Verify they're in `~/.env` now
3. Reload shell: `source ~/.zshrc`
4. Verify with `echo $ZOTERO_API_KEY`

Old line to remove:
```bash
export ZOTERO_API_KEY="Y6HAwgm6SKjjhMoi8qWBU7FS"  # ❌ Delete this
export ZOTERO_USER_ID="6632230"                    # ❌ Delete this
```

## Environment Variable Reference

| Variable | Purpose | Where Set | Required |
|----------|---------|-----------|----------|
| `ZOTERO_USER_ID` | Zotero account ID | `~/.env` | ✅ Yes |
| `ZOTERO_API_KEY` | Zotero API key | `~/.env` | ✅ Yes |
| `ZOTERO_DB_PATH` | Local Zotero DB path | `~/.env` | ❌ No (default: `~/Zotero/zotero.sqlite`) |
| `UNPAYWALL_EMAIL` | Email for Unpaywall API | `~/.env` | ❌ No (default: `user@example.com`) |
| `OPENAI_API_KEY` | OpenAI API key | `~/.env` | ❌ No |
| `PERPLEXITY_API_KEY` | Perplexity API key | `~/.env` | ❌ No |
| `GOOGLE_API_KEY` | Google API key | `~/.env` | ❌ No |
| `GROQ_API_KEY` | Groq API key | `~/.env` | ❌ No |

## Getting Your Credentials

### Zotero

1. Go to https://www.zotero.org/settings/keys
2. Click "Create New API Key"
3. Set permissions to "Library Access"
4. Copy the **User ID** (numeric) and **API Key** to `~/.env`

### OpenAI

1. Go to https://platform.openai.com/api-keys
2. Create a new API key
3. Copy to `~/.env`

### Perplexity

1. Go to https://www.perplexity.ai/settings/api
2. Create an API key
3. Copy to `~/.env`

### Google/Gemini

1. Go to https://aistudio.google.com/apikey
2. Create an API key
3. Copy to `~/.env`

### Groq

1. Go to https://console.groq.com/keys
2. Create an API key
3. Copy to `~/.env`

## Next Steps

- ✅ Created `~/.env` with your credentials
- ✅ Updated `~/.zshrc` to load `~/.env`
- ✅ Set permissions to `600`
- ✅ Updated skill code to use system environment
- ✅ Removed old credential exports from `~/.zshrc`

**Now test the skills in Claude Code:**

```bash
claude
> /zotero collections
> /pdf-finder "10.1145/3706598"
```

All credentials are now centralized, secure, and automatically available!
