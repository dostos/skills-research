#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "httpx>=0.25.0",
# ]
# ///
"""
Zotero API Helper - Direct HTTP API for Zotero

Usage:
    # As a script
    uv run zotero_api.py collections
    uv run zotero_api.py items --limit 10
    uv run zotero_api.py search "machine learning"

    # As a module
    from zotero_api import ZoteroAPI
    zot = ZoteroAPI()
    items = zot.items(limit=10)
"""

import os
import re
import httpx
from typing import Optional, Any
from pathlib import Path

# =============================================================================
# AUTO-LOAD CREDENTIALS
# =============================================================================

def load_env_from_dotenv(skill_dir: Path = None) -> dict[str, str]:
    """Load environment variables from local .env file (skill-specific override)"""
    env_vars = {}

    # Try skill-specific .env first
    if skill_dir:
        dotenv_file = Path(skill_dir) / ".env"
        if dotenv_file.exists():
            content = dotenv_file.read_text()
            # Match: VAR=value or VAR="value" or VAR='value'
            for line in content.split('\n'):
                line = line.strip()
                if line and not line.startswith('#'):
                    match = re.match(r'(\w+)=["\']?([^"\'#]+)["\']?', line)
                    if match:
                        env_vars[match.group(1)] = match.group(2).strip()

    return env_vars

def get_credentials() -> tuple[str, str]:
    """Get Zotero credentials from environment variables.

    Credentials are loaded via ~/.zshrc which sources ~/.env
    Optional: skill-specific .env can override via ZOTERO_USER_ID and ZOTERO_API_KEY
    """
    # Try local .env override first (skill directory)
    local_env = load_env_from_dotenv(Path(__file__).parent)
    user_id = local_env.get('ZOTERO_USER_ID') or os.environ.get('ZOTERO_USER_ID')
    api_key = local_env.get('ZOTERO_API_KEY') or os.environ.get('ZOTERO_API_KEY')

    # Fail fast if missing
    if not user_id or not api_key:
        raise ValueError(
            "Zotero credentials not found. Please set ZOTERO_USER_ID and ZOTERO_API_KEY "
            "in ~/.env or in a .env file in the skill directory. "
            "Get your credentials from https://www.zotero.org/settings/keys"
        )

    return user_id, api_key

# =============================================================================
# ZOTERO API CLASS
# =============================================================================

class ZoteroAPI:
    """Zotero HTTP API client with local-first fallback to web API"""

    LOCAL_API = "http://127.0.0.1:23119/api/users/0"
    WEB_API = "https://api.zotero.org"

    def __init__(self, user_id: str = None, api_key: str = None):
        if user_id and api_key:
            self.user_id = user_id
            self.api_key = api_key
        else:
            self.user_id, self.api_key = get_credentials()

        self.headers = {
            "Zotero-API-Version": "3",
            "Zotero-API-Key": self.api_key
        }
        self.base_url = f"{self.WEB_API}/users/{self.user_id}"
        self._last_version = None

    @property
    def library_version(self) -> Optional[int]:
        """Get last known library version"""
        return self._last_version

    # -------------------------------------------------------------------------
    # Core Request Methods
    # -------------------------------------------------------------------------

    def _get(self, endpoint: str, params: dict = None, use_local: bool = True) -> tuple[Any, dict]:
        """GET request with local-first fallback. Returns (data, headers)"""
        if use_local:
            try:
                resp = httpx.get(f"{self.LOCAL_API}{endpoint}", params=params, timeout=2)
                if resp.status_code == 200:
                    return resp.json(), dict(resp.headers)
            except:
                pass

        resp = httpx.get(f"{self.base_url}{endpoint}", headers=self.headers, params=params, timeout=30)
        resp.raise_for_status()
        self._last_version = int(resp.headers.get('Last-Modified-Version', 0))
        return resp.json(), dict(resp.headers)

    def _get_raw(self, endpoint: str, params: dict = None) -> str:
        """GET request returning raw text (for export formats)"""
        try:
            resp = httpx.get(f"{self.LOCAL_API}{endpoint}", params=params, timeout=2)
            if resp.status_code == 200:
                return resp.text
        except:
            pass

        resp = httpx.get(f"{self.base_url}{endpoint}", headers=self.headers, params=params, timeout=30)
        resp.raise_for_status()
        return resp.text

    def _post(self, endpoint: str, data: Any) -> dict:
        """POST request (web API only)"""
        headers = {**self.headers, "Content-Type": "application/json"}
        resp = httpx.post(f"{self.base_url}{endpoint}", headers=headers, json=data, timeout=30)
        resp.raise_for_status()
        self._last_version = int(resp.headers.get('Last-Modified-Version', 0))
        return resp.json() if resp.text else {}

    def _patch(self, endpoint: str, data: Any, version: int) -> bool:
        """PATCH request with version control"""
        headers = {
            **self.headers,
            "Content-Type": "application/json",
            "If-Unmodified-Since-Version": str(version)
        }
        resp = httpx.patch(f"{self.base_url}{endpoint}", headers=headers, json=data, timeout=30)
        if resp.status_code == 412:
            raise VersionConflictError(f"Version conflict (expected {version})")
        resp.raise_for_status()
        self._last_version = int(resp.headers.get('Last-Modified-Version', 0))
        return resp.status_code == 204

    def _delete(self, endpoint: str, params: dict, version: int) -> bool:
        """DELETE request with version control"""
        headers = {
            **self.headers,
            "If-Unmodified-Since-Version": str(version)
        }
        resp = httpx.delete(f"{self.base_url}{endpoint}", headers=headers, params=params, timeout=30)
        if resp.status_code == 412:
            raise VersionConflictError(f"Version conflict (expected {version})")
        resp.raise_for_status()
        self._last_version = int(resp.headers.get('Last-Modified-Version', 0))
        return resp.status_code == 204

    # -------------------------------------------------------------------------
    # Read Operations
    # -------------------------------------------------------------------------

    def items(self, limit: int = 25, start: int = 0, **kwargs) -> list[dict]:
        """Get items. kwargs: q, qmode, itemType, tag, sort, direction, since"""
        params = {"limit": limit, "start": start, **kwargs}
        data, _ = self._get("/items", params, use_local=False)  # Local /items is buggy
        return data

    def items_top(self, limit: int = 25, start: int = 0, **kwargs) -> list[dict]:
        """Get top-level items only"""
        params = {"limit": limit, "start": start, **kwargs}
        data, _ = self._get("/items/top", params, use_local=False)
        return data

    def item(self, key: str) -> dict:
        """Get single item by key"""
        data, _ = self._get(f"/items/{key}", use_local=False)
        return data

    def item_children(self, key: str) -> list[dict]:
        """Get child items (notes, attachments)"""
        data, _ = self._get(f"/items/{key}/children", use_local=False)
        return data

    # -------------------------------------------------------------------------
    # PDF / Attachment Operations
    # -------------------------------------------------------------------------

    def get_pdf_path(self, item_key: str) -> Optional[Path]:
        """Get local PDF path for a Zotero item.

        Args:
            item_key: Zotero item key (parent item, not attachment)

        Returns:
            Path to PDF file if found, None otherwise
        """
        # First try local SQLite database (faster, more reliable)
        pdf_path = self._get_pdf_from_sqlite(item_key)
        if pdf_path:
            return pdf_path

        # Fallback to API
        try:
            children = self.item_children(item_key)
            for child in children:
                data = child.get("data", {})
                if data.get("contentType") == "application/pdf":
                    att_key = child.get("key")
                    return self._resolve_attachment_path(att_key, data.get("filename"))
        except:
            pass
        return None

    def _get_pdf_from_sqlite(self, item_key: str) -> Optional[Path]:
        """Query local Zotero SQLite for PDF attachment path."""
        import sqlite3

        db_path = Path.home() / "Zotero" / "zotero.sqlite"
        if not db_path.exists():
            return None

        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cursor = conn.cursor()

            # Find PDF attachments for this item
            cursor.execute("""
                SELECT child.key, ia.path
                FROM items parent
                JOIN items child ON child.itemID IN (
                    SELECT itemID FROM itemAttachments WHERE parentItemID = parent.itemID
                )
                JOIN itemAttachments ia ON ia.itemID = child.itemID
                WHERE parent.key = ? AND ia.contentType = 'application/pdf'
                LIMIT 1
            """, (item_key,))

            row = cursor.fetchone()
            conn.close()

            if row:
                att_key, path = row
                return self._resolve_storage_path(att_key, path)
        except Exception:
            pass
        return None

    def _resolve_storage_path(self, att_key: str, path: str) -> Optional[Path]:
        """Resolve Zotero storage path to actual file path.

        Handles both:
        - storage:filename.pdf -> ~/Zotero/storage/{key}/filename.pdf
        - attachments:relative/path.pdf -> linked file location
        """
        if not path:
            return None

        zotero_data = Path.home() / "Zotero"

        if path.startswith("storage:"):
            filename = path[8:]  # Remove "storage:" prefix
            file_path = zotero_data / "storage" / att_key / filename
            return file_path if file_path.exists() else None

        elif path.startswith("attachments:"):
            # Linked attachment - resolve from base directory
            relative = path[12:]  # Remove "attachments:" prefix
            # Try common base directories
            for base in [zotero_data / "attachments", Path.home() / "Zotero Attachments"]:
                file_path = base / relative
                if file_path.exists():
                    return file_path
        return None

    def _resolve_attachment_path(self, att_key: str, filename: str = None) -> Optional[Path]:
        """Resolve attachment key to local file path."""
        storage_dir = Path.home() / "Zotero" / "storage" / att_key
        if storage_dir.exists():
            # Find PDF in directory
            pdfs = list(storage_dir.glob("*.pdf"))
            if pdfs:
                return pdfs[0]
            # Try specific filename
            if filename:
                file_path = storage_dir / filename
                if file_path.exists():
                    return file_path
        return None

    def get_attachment_keys(self, item_key: str) -> list[dict]:
        """Get all attachments for an item with their keys and types.

        Returns list of dicts with: key, filename, contentType, path (if local)
        """
        attachments = []

        # Try SQLite first
        import sqlite3
        db_path = Path.home() / "Zotero" / "zotero.sqlite"
        if db_path.exists():
            try:
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT child.key, ia.path, ia.contentType
                    FROM items parent
                    JOIN items child ON child.itemID IN (
                        SELECT itemID FROM itemAttachments WHERE parentItemID = parent.itemID
                    )
                    JOIN itemAttachments ia ON ia.itemID = child.itemID
                    WHERE parent.key = ?
                """, (item_key,))

                for row in cursor.fetchall():
                    att_key, path, content_type = row
                    local_path = self._resolve_storage_path(att_key, path)
                    attachments.append({
                        "key": att_key,
                        "contentType": content_type,
                        "path": str(local_path) if local_path else None
                    })
                conn.close()
                return attachments
            except:
                pass

        # Fallback to API
        try:
            children = self.item_children(item_key)
            for child in children:
                data = child.get("data", {})
                if data.get("itemType") == "attachment":
                    att_key = child.get("key")
                    local_path = self._resolve_attachment_path(att_key, data.get("filename"))
                    attachments.append({
                        "key": att_key,
                        "filename": data.get("filename"),
                        "contentType": data.get("contentType"),
                        "path": str(local_path) if local_path else None
                    })
        except:
            pass
        return attachments

    def collections(self, top_only: bool = False) -> list[dict]:
        """Get collections"""
        endpoint = "/collections/top" if top_only else "/collections"
        data, _ = self._get(endpoint)
        return data

    def collection_items(self, key: str, top_only: bool = True, **kwargs) -> list[dict]:
        """Get items in a collection"""
        endpoint = f"/collections/{key}/items/top" if top_only else f"/collections/{key}/items"
        data, _ = self._get(endpoint, kwargs)
        return data

    def tags(self) -> list[dict]:
        """Get all tags"""
        data, _ = self._get("/tags")
        return data

    def searches(self) -> list[dict]:
        """Get saved searches"""
        data, _ = self._get("/searches")
        return data

    def search(self, query: str, mode: str = "titleCreatorYear", limit: int = 25) -> list[dict]:
        """Search items by query"""
        return self.items_top(limit=limit, q=query, qmode=mode)

    # -------------------------------------------------------------------------
    # Export Operations
    # -------------------------------------------------------------------------

    def export(self, format: str = "bibtex", limit: int = 100, **kwargs) -> str:
        """Export items in specified format: bibtex, ris, csljson, mods, tei"""
        params = {"format": format, "limit": limit, **kwargs}
        return self._get_raw("/items/top", params)

    # -------------------------------------------------------------------------
    # Write Operations
    # -------------------------------------------------------------------------

    def create_item(self, item_type: str, **fields) -> str:
        """Create a new item. Returns item key."""
        template = self.get_template(item_type)
        template.update(fields)
        result = self._post("/items", [template])
        if result.get("successful"):
            return result["successful"]["0"]["key"]
        raise ZoteroError(f"Failed to create item: {result}")

    def update_item(self, key: str, **updates) -> bool:
        """Update item fields. Fetches current version automatically."""
        item = self.item(key)
        version = item["version"]
        return self._patch(f"/items/{key}", updates, version)

    def delete_item(self, key: str) -> bool:
        """Delete an item"""
        # Get library version
        self.items_top(limit=1)
        return self._delete("/items", {"itemKey": key}, self._last_version)

    def create_collection(self, name: str, parent: str = None) -> str:
        """Create a new collection. Returns collection key."""
        data = {"name": name, "parentCollection": parent or False}
        result = self._post("/collections", [data])
        if result.get("successful"):
            return result["successful"]["0"]["key"]
        raise ZoteroError(f"Failed to create collection: {result}")

    def delete_collection(self, key: str) -> bool:
        """Delete a collection"""
        coll, _ = self._get(f"/collections/{key}")
        version = coll["version"]
        return self._delete("/collections", {"collectionKey": key}, version)

    # -------------------------------------------------------------------------
    # Schema / Templates
    # -------------------------------------------------------------------------

    def get_template(self, item_type: str) -> dict:
        """Get empty template for item type"""
        resp = httpx.get(f"{self.WEB_API}/items/new", params={"itemType": item_type}, timeout=10)
        return resp.json()

    def item_types(self) -> list[dict]:
        """Get all available item types"""
        resp = httpx.get(f"{self.WEB_API}/itemTypes", timeout=10)
        return resp.json()

    def item_fields(self, item_type: str) -> list[dict]:
        """Get fields for an item type"""
        resp = httpx.get(f"{self.WEB_API}/itemTypeFields", params={"itemType": item_type}, timeout=10)
        return resp.json()

    # -------------------------------------------------------------------------
    # DOI Import Operations
    # -------------------------------------------------------------------------

    def fetch_doi_metadata(self, doi: str) -> dict:
        """Fetch metadata from CrossRef API for a given DOI"""
        url = f"https://api.crossref.org/works/{doi}"
        headers = {"User-Agent": "Zotero-API-Helper/1.0"}
        resp = httpx.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        return resp.json()["message"]

    def _crossref_to_zotero(self, cr: dict, collections: list[str] = None, tags: list[str] = None) -> dict:
        """Convert CrossRef metadata to Zotero item format"""
        # Determine item type
        item_type = "journalArticle"
        container = cr.get("container-title", [""])[0]
        cr_type = cr.get("type", "").lower()
        if "conference" in cr_type or "proceedings" in cr_type or "proceedings" in container.lower():
            item_type = "conferencePaper"

        # Get creators
        creators = []
        for author in cr.get("author", []):
            creators.append({
                "creatorType": "author",
                "firstName": author.get("given", ""),
                "lastName": author.get("family", "")
            })

        # Get date
        date_parts = cr.get("published", {}).get("date-parts", [[]])[0]
        if not date_parts:
            date_parts = cr.get("issued", {}).get("date-parts", [[]])[0]
        date = "-".join(str(p) for p in date_parts) if date_parts else ""

        # Build item
        item = {
            "itemType": item_type,
            "title": cr.get("title", [""])[0],
            "creators": creators,
            "date": date,
            "DOI": cr.get("DOI", ""),
            "url": cr.get("URL", ""),
            "abstractNote": cr.get("abstract", ""),
        }

        if collections:
            item["collections"] = collections
        if tags:
            item["tags"] = [{"tag": t} for t in tags]

        if item_type == "journalArticle":
            item["publicationTitle"] = container
            item["volume"] = cr.get("volume", "")
            item["issue"] = cr.get("issue", "")
            item["pages"] = cr.get("page", "")
        else:
            item["conferenceName"] = container
            item["proceedingsTitle"] = container
            item["pages"] = cr.get("page", "")

        return item

    def create_item_from_doi(self, doi: str, collections: list[str] = None, tags: list[str] = None) -> str:
        """Create a Zotero item from DOI. Returns item key.

        Args:
            doi: DOI string (e.g., "10.1145/3706598.3714033")
            collections: List of collection keys to add the item to
            tags: List of tag strings
        """
        # Fetch metadata from CrossRef
        cr = self.fetch_doi_metadata(doi)

        # Convert to Zotero format
        item_data = self._crossref_to_zotero(cr, collections, tags)

        # Get template and merge
        template = self.get_template(item_data["itemType"])
        for key, value in item_data.items():
            if key in template or key in ["collections", "tags"]:
                template[key] = value

        # Create item
        result = self._post("/items", [template])

        if result.get("successful"):
            return result["successful"]["0"]["key"]
        elif result.get("unchanged"):
            return list(result["unchanged"].keys())[0]
        raise ZoteroError(f"Failed to create item from DOI: {result}")

# =============================================================================
# EXCEPTIONS
# =============================================================================

class ZoteroError(Exception):
    pass

class VersionConflictError(ZoteroError):
    pass

# =============================================================================
# CLI
# =============================================================================

def main():
    import sys
    import json

    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]
    args = sys.argv[2:]

    zot = ZoteroAPI()

    def add_doi(doi, collection=None, tags=None):
        """Add item by DOI"""
        colls = [collection] if collection else None
        tag_list = tags.split(",") if tags else None
        key = zot.create_item_from_doi(doi, collections=colls, tags=tag_list)
        return {"key": key, "doi": doi}

    def get_pdf(key):
        """Get PDF path for an item"""
        path = zot.get_pdf_path(key)
        return {"key": key, "pdf_path": str(path) if path else None}

    def get_attachments(key):
        """Get all attachments for an item"""
        return zot.get_attachment_keys(key)

    commands = {
        "items": lambda: zot.items_top(limit=int(args[0]) if args else 10),
        "collections": lambda: zot.collections(top_only="--top" in args),
        "tags": lambda: zot.tags(),
        "searches": lambda: zot.searches(),
        "search": lambda: zot.search(args[0] if args else "", limit=int(args[1]) if len(args) > 1 else 25),
        "item": lambda: zot.item(args[0]) if args else None,
        "export": lambda: print(zot.export(args[0] if args else "bibtex")) or [],
        "types": lambda: zot.item_types(),
        "template": lambda: zot.get_template(args[0]) if args else None,
        "credentials": lambda: {"user_id": zot.user_id, "api_key": (zot.api_key[:8] + "..." if zot.api_key and len(zot.api_key) > 8 else "***")},
        "add-doi": lambda: add_doi(args[0] if args else None, args[1] if len(args) > 1 else None, args[2] if len(args) > 2 else None),
        "pdf": lambda: get_pdf(args[0]) if args else None,
        "attachments": lambda: get_attachments(args[0]) if args else None,
    }

    if cmd not in commands:
        print(f"Unknown command: {cmd}")
        print(f"Available: {', '.join(commands.keys())}")
        sys.exit(1)

    result = commands[cmd]()
    if result is not None:
        if isinstance(result, str):
            print(result)
        else:
            print(json.dumps(result, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
