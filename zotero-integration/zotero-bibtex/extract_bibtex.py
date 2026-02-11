#!/usr/bin/env python3
"""Extract BibTeX entries from local Zotero SQLite database."""

import argparse
import sqlite3
import re
import sys
import os
from pathlib import Path
from typing import Optional


def get_zotero_db_path() -> Path:
    """Get the Zotero database path from environment or default."""
    db_path = os.environ.get("ZOTERO_DB_PATH")
    if db_path:
        return Path(db_path).expanduser()
    return Path.home() / "Zotero" / "zotero.sqlite"


def connect_db(db_path: Path) -> sqlite3.Connection:
    """Connect to Zotero database (read-only)."""
    if not db_path.exists():
        raise FileNotFoundError(f"Zotero database not found: {db_path}")
    # Connect in read-only mode using URI
    uri = f"file:{db_path}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def get_item_type_map(conn: sqlite3.Connection) -> dict:
    """Get mapping from itemTypeID to type name."""
    cursor = conn.execute("SELECT itemTypeID, typeName FROM itemTypes")
    return {row[0]: row[1] for row in cursor.fetchall()}


def get_field_map(conn: sqlite3.Connection) -> dict:
    """Get mapping from fieldID to field name."""
    cursor = conn.execute("SELECT fieldID, fieldName FROM fields")
    return {row[0]: row[1] for row in cursor.fetchall()}


def get_creator_type_map(conn: sqlite3.Connection) -> dict:
    """Get mapping from creatorTypeID to type name."""
    cursor = conn.execute("SELECT creatorTypeID, creatorType FROM creatorTypes")
    return {row[0]: row[1] for row in cursor.fetchall()}


def zotero_type_to_bibtex(zotero_type: str) -> str:
    """Map Zotero item type to BibTeX entry type."""
    mapping = {
        "journalArticle": "article",
        "conferencePaper": "inproceedings",
        "book": "book",
        "bookSection": "incollection",
        "thesis": "phdthesis",
        "report": "techreport",
        "webpage": "misc",
        "preprint": "misc",
        "manuscript": "unpublished",
    }
    return mapping.get(zotero_type, "misc")


def escape_latex(text: str) -> str:
    """Escape special LaTeX characters."""
    if not text:
        return ""
    # Preserve existing braces for special chars
    text = text.replace("&", r"\&")
    text = text.replace("%", r"\%")
    text = text.replace("$", r"\$")
    text = text.replace("#", r"\#")
    text = text.replace("_", r"\_")
    return text


def format_authors(creators: list) -> str:
    """Format creator list as BibTeX author string."""
    authors = []
    for c in creators:
        if c.get("lastName"):
            if c.get("firstName"):
                authors.append(f"{c['lastName']}, {c['firstName']}")
            else:
                authors.append(c["lastName"])
        elif c.get("name"):
            authors.append(c["name"])
    return " and ".join(authors)


def generate_citation_key(item: dict, creators: list) -> str:
    """Generate a citation key: firstauthor_year_firstword."""
    # Get first author's last name
    author = "unknown"
    for c in creators:
        if c.get("creatorType") == "author" and c.get("lastName"):
            author = c["lastName"].lower()
            # Remove non-alphanumeric
            author = re.sub(r"[^a-z]", "", author)
            break

    # Get year
    year = item.get("date", "")[:4] if item.get("date") else "nodate"

    # Get first significant word from title
    title = item.get("title", "untitled")
    words = re.findall(r"[a-zA-Z]+", title)
    stop_words = {"a", "an", "the", "on", "in", "of", "for", "to", "and", "with"}
    first_word = "untitled"
    for w in words:
        if w.lower() not in stop_words:
            first_word = w.lower()
            break

    return f"{author}{year}{first_word}"


def get_item_fields(conn: sqlite3.Connection, item_id: int, field_map: dict) -> dict:
    """Get all fields for an item."""
    cursor = conn.execute("""
        SELECT fieldID, value FROM itemData
        JOIN itemDataValues USING (valueID)
        WHERE itemID = ?
    """, (item_id,))

    fields = {}
    for field_id, value in cursor.fetchall():
        field_name = field_map.get(field_id, f"field{field_id}")
        fields[field_name] = value
    return fields


def get_item_creators(conn: sqlite3.Connection, item_id: int, creator_type_map: dict) -> list:
    """Get all creators for an item."""
    cursor = conn.execute("""
        SELECT c.firstName, c.lastName, ic.creatorTypeID, ic.orderIndex
        FROM itemCreators ic
        JOIN creators c ON ic.creatorID = c.creatorID
        WHERE ic.itemID = ?
        ORDER BY ic.orderIndex
    """, (item_id,))

    creators = []
    for first, last, type_id, _ in cursor.fetchall():
        creators.append({
            "firstName": first or "",
            "lastName": last or "",
            "creatorType": creator_type_map.get(type_id, "author")
        })
    return creators


def item_to_bibtex(item_type: str, fields: dict, creators: list, key: str) -> str:
    """Convert item data to BibTeX string."""
    bibtex_type = zotero_type_to_bibtex(item_type)

    lines = [f"@{bibtex_type}{{{key},"]

    # Authors
    authors = [c for c in creators if c.get("creatorType") == "author"]
    if authors:
        lines.append(f"  author    = {{{format_authors(authors)}}},")

    # Editors
    editors = [c for c in creators if c.get("creatorType") == "editor"]
    if editors:
        lines.append(f"  editor    = {{{format_authors(editors)}}},")

    # Title
    if fields.get("title"):
        lines.append(f"  title     = {{{escape_latex(fields['title'])}}},")

    # Journal/Booktitle (only use one)
    booktitle_added = False
    if fields.get("publicationTitle"):
        if bibtex_type == "article":
            lines.append(f"  journal   = {{{escape_latex(fields['publicationTitle'])}}},")
        else:
            lines.append(f"  booktitle = {{{escape_latex(fields['publicationTitle'])}}},")
            booktitle_added = True

    if not booktitle_added and fields.get("proceedingsTitle"):
        lines.append(f"  booktitle = {{{escape_latex(fields['proceedingsTitle'])}}},")
        booktitle_added = True

    if not booktitle_added and fields.get("conferenceName"):
        lines.append(f"  booktitle = {{{escape_latex(fields['conferenceName'])}}},")
        booktitle_added = True

    # Year
    if fields.get("date"):
        year = fields["date"][:4]
        lines.append(f"  year      = {{{year}}},")

    # Volume, Number, Pages
    if fields.get("volume"):
        lines.append(f"  volume    = {{{fields['volume']}}},")
    if fields.get("issue"):
        lines.append(f"  number    = {{{fields['issue']}}},")
    if fields.get("pages"):
        pages = fields["pages"].replace("-", "--")
        lines.append(f"  pages     = {{{pages}}},")

    # Publisher
    if fields.get("publisher"):
        lines.append(f"  publisher = {{{escape_latex(fields['publisher'])}}},")

    # DOI
    if fields.get("DOI"):
        lines.append(f"  doi       = {{{fields['DOI']}}},")

    # URL (only if no DOI)
    elif fields.get("url"):
        lines.append(f"  url       = {{{fields['url']}}},")

    # Remove trailing comma from last line
    lines[-1] = lines[-1].rstrip(",")
    lines.append("}")

    return "\n".join(lines)


def search_by_doi(conn: sqlite3.Connection, doi: str) -> list:
    """Find items by DOI."""
    cursor = conn.execute("""
        SELECT DISTINCT i.itemID, it.typeName
        FROM items i
        JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
        JOIN itemData id ON i.itemID = id.itemID
        JOIN itemDataValues idv ON id.valueID = idv.valueID
        JOIN fields f ON id.fieldID = f.fieldID
        WHERE f.fieldName = 'DOI' AND LOWER(idv.value) = LOWER(?)
        AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
    """, (doi,))
    return cursor.fetchall()


def search_by_title(conn: sqlite3.Connection, query: str, limit: int = 100) -> list:
    """Search items by title."""
    cursor = conn.execute("""
        SELECT DISTINCT i.itemID, it.typeName
        FROM items i
        JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
        JOIN itemData id ON i.itemID = id.itemID
        JOIN itemDataValues idv ON id.valueID = idv.valueID
        JOIN fields f ON id.fieldID = f.fieldID
        WHERE f.fieldName = 'title' AND idv.value LIKE ?
        AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
        LIMIT ?
    """, (f"%{query}%", limit))
    return cursor.fetchall()


def get_collection_items(conn: sqlite3.Connection, collection_name: str, limit: int = 100) -> list:
    """Get all items in a collection."""
    cursor = conn.execute("""
        SELECT DISTINCT i.itemID, it.typeName
        FROM items i
        JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
        JOIN collectionItems ci ON i.itemID = ci.itemID
        JOIN collections c ON ci.collectionID = c.collectionID
        WHERE c.collectionName LIKE ?
        AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
        LIMIT ?
    """, (f"%{collection_name}%", limit))
    return cursor.fetchall()


def main():
    parser = argparse.ArgumentParser(description="Extract BibTeX from Zotero database")
    parser.add_argument("--doi", help="DOI(s) to search for (comma-separated)")
    parser.add_argument("--search", help="Search query for title/author")
    parser.add_argument("--collection", help="Collection name to export")
    parser.add_argument("--limit", type=int, default=100, help="Max results")
    parser.add_argument("--out", help="Output file (default: stdout)")
    parser.add_argument("--db", help="Zotero database path")
    parser.add_argument("--key-format", choices=["author_year", "zotero"],
                        default="author_year", help="Citation key format")

    args = parser.parse_args()

    if not any([args.doi, args.search, args.collection]):
        parser.error("Must specify --doi, --search, or --collection")

    # Connect to database
    db_path = Path(args.db) if args.db else get_zotero_db_path()
    conn = connect_db(db_path)

    # Get mappings
    field_map = get_field_map(conn)
    creator_type_map = get_creator_type_map(conn)

    # Find items
    items = []
    if args.doi:
        for doi in args.doi.split(","):
            items.extend(search_by_doi(conn, doi.strip()))
    elif args.search:
        items = search_by_title(conn, args.search, args.limit)
    elif args.collection:
        items = get_collection_items(conn, args.collection, args.limit)

    if not items:
        print("No items found", file=sys.stderr)
        sys.exit(1)

    # Generate BibTeX
    bibtex_entries = []
    seen_keys = set()

    for item_id, item_type in items:
        fields = get_item_fields(conn, item_id, field_map)
        creators = get_item_creators(conn, item_id, creator_type_map)

        # Generate unique key
        key = generate_citation_key(fields, creators)
        if key in seen_keys:
            suffix = 1
            while f"{key}{chr(ord('a') + suffix - 1)}" in seen_keys:
                suffix += 1
            key = f"{key}{chr(ord('a') + suffix - 1)}"
        seen_keys.add(key)

        bibtex = item_to_bibtex(item_type, fields, creators, key)
        bibtex_entries.append(bibtex)

    # Output
    output = "\n\n".join(bibtex_entries)
    if args.out:
        Path(args.out).write_text(output + "\n")
        print(f"Exported {len(bibtex_entries)} entries to {args.out}", file=sys.stderr)
    else:
        print(output)

    conn.close()


if __name__ == "__main__":
    main()
