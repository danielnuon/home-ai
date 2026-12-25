"""Tests for the digest column migration and scan behavior (spec v2 §7.3)."""

import os
import sqlite3
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.layout import class_dir
from aiplatform.vault.scan import scan_class


def _make_vault(tmp_path: Path, cls: DataClass, notes: dict[str, str]) -> Path:
    """Create a vault root with notes in the class's notes folder."""
    root = tmp_path
    class_path = class_dir(root, cls)
    notes_dir = class_path / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    for rel, content in notes.items():
        parts = rel.rsplit("/", 1)
        if len(parts) == 2:
            (notes_dir / parts[0]).mkdir(parents=True, exist_ok=True)
        (notes_dir / rel).write_text(content, encoding="utf-8")
    return root


def _make_index_old(tmp_path: Path, cls: DataClass) -> Index:
    """Create an Index with the old schema (no digest column) then call migrate()."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    # Build old schema without digest column
    old_schema = """
CREATE TABLE IF NOT EXISTS notes (
    rel TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    title TEXT NOT NULL,
    area TEXT,
    status TEXT,
    due TEXT,
    next_action TEXT,
    lead_days INTEGER,
    priority INTEGER,
    updated TEXT,
    mtime REAL NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    rel TEXT NOT NULL REFERENCES notes(rel) ON DELETE CASCADE,
    line INTEGER NOT NULL,
    text TEXT NOT NULL,
    done INTEGER NOT NULL,
    PRIMARY KEY (rel, line)
);
CREATE TABLE IF NOT EXISTS problems (
    rel TEXT PRIMARY KEY,
    message TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(rel UNINDEXED, title, body);
"""
    conn.executescript(old_schema)
    idx = Index(conn)
    return idx


def _note_content(title: str, body: str, due: str = "2026-12-01") -> str:
    """Return a valid note with front matter."""
    return f"---\ntype: note\ntitle: {title}\ndue: {due}\n---\n\n{body}\n"


class TestIndexDigestUpgrade:
    """Test: digest column migration and scan behavior with digest."""

    def test_migrate_twice_no_error(self, tmp_path: Path) -> None:
        """migrate() on an old schema adds digest; running again is safe."""
        idx = _make_index_old(tmp_path, DataClass.INTERNAL)
        # Insert a row using the old schema
        idx.conn.execute(
            "INSERT INTO notes (rel, type, title, body, mtime) VALUES (?, ?, ?, ?, ?)",
            ("doc.md", "note", "Test", "hello", 1700000000.0),
        )
        # First migrate adds digest
        idx.migrate()
        # Second migrate should not error
        idx.migrate()
        # Row is still there
        rows = idx.conn.execute("SELECT * FROM notes").fetchall()
        assert len(rows) == 1
        # Digest should be the default empty string
        assert rows[0][-1] == ""  # last column is digest

    def test_scan_detects_unchanged_by_digest(self, tmp_path: Path) -> None:
        """A note with unchanged timestamp and digest counts as unchanged."""
        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"doc.md": _note_content("Test Note", "some body text")},
        )
        conn = sqlite3.connect(":memory:", isolation_level=None)
        idx = Index(conn)
        idx.migrate()

        # Initial scan
        report = scan_class(root, DataClass.INTERNAL, idx)
        assert report.indexed == 1
        assert report.unchanged == 0

        # Scan again without any changes
        report = scan_class(root, DataClass.INTERNAL, idx)
        assert report.indexed == 0
        assert report.unchanged == 1

    def test_scan_detects_edit_with_restored_mtime(self, tmp_path: Path) -> None:
        """Changing front matter and restoring mtime is detected via digest."""
        notes_dir = tmp_path / "internal" / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        file_path = notes_dir / "doc.md"
        old_content = _note_content("Test Note", "some body text", "2026-12-01")
        file_path.write_text(old_content, encoding="utf-8")

        # Record original mtime
        original_mtime_ns = os.stat(file_path).st_mtime_ns

        conn = sqlite3.connect(":memory:", isolation_level=None)
        idx = Index(conn)
        idx.migrate()

        # Initial scan
        report = scan_class(tmp_path, DataClass.INTERNAL, idx)
        assert report.indexed == 1

        # Change only the due date
        new_content = _note_content("Test Note", "some body text", "2026-12-02")
        file_path.write_text(new_content, encoding="utf-8")

        # Restore the original mtime
        os.utime(file_path, ns=(int(original_mtime_ns), int(original_mtime_ns)))

        # Scan again - should detect the change because digest differs
        report = scan_class(tmp_path, DataClass.INTERNAL, idx)
        assert report.indexed == 1
        assert report.unchanged == 0

        # Verify the updated date is in the index
        row = idx.conn.execute("SELECT due FROM notes WHERE rel = ?", ("notes/doc.md",)).fetchone()
        assert row[0] == "2026-12-02"
