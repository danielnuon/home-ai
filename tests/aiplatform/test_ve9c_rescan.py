"""Tests for rescanning a populated old index and atomic note replacement."""

import hashlib
import inspect
import os
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import split_front_matter
from aiplatform.vault.scan import scan_class
from tests.aiplatform.test_index_digest_upgrade import (
    _make_index_old,
    _make_vault,
    _note_content,
)


class TestRescanPopulatedOldIndex:
    """Test: migrate twice on a populated old index, scan, then atomic replace."""

    def test_migrate_twice_scan_updates_once(self, tmp_path: Path) -> None:
        """Migrate twice on the same populated old index, then scan must update once."""
        # Create a valid note file using _make_vault and _note_content
        original_content = _note_content(
            "Test Note",
            "The quick brown fox jumps",
            "2026-12-01",
        )
        _make_vault(tmp_path, DataClass.INTERNAL, {"doc.md": original_content})

        # Record the file's mtime
        file_path = tmp_path / "internal" / "notes" / "doc.md"
        original_mtime = os.stat(file_path).st_mtime

        # Build an old-schema index and insert a row with matching mtime but stale body
        idx = _make_index_old(tmp_path, DataClass.INTERNAL)
        idx.conn.execute(
            "INSERT INTO notes (rel, type, title, body, mtime) VALUES (?, ?, ?, ?, ?)",
            ("notes/doc.md", "note", "Test Note", "stale body text", original_mtime),
        )

        # Populate the old notes_fts table with the stale body before migration
        idx.conn.execute(
            "INSERT INTO notes_fts (rel, title, body) VALUES (?, ?, ?)",
            ("notes/doc.md", "Test Note", "stale body text"),
        )

        # Prove the stale term is present before the first scan
        stale_before = idx.conn.execute(
            "SELECT rel FROM notes_fts WHERE notes_fts MATCH 'stale'"
        ).fetchall()
        assert len(stale_before) == 1

        # Run migrate twice on the same index
        idx.migrate()
        idx.migrate()

        # After migrate: exactly one row for notes/doc.md with original mtime,
        # exact original stored body, and digest empty string.
        rows = idx.conn.execute(
            "SELECT rel, mtime, body, digest FROM notes WHERE rel = ?",
            ("notes/doc.md",),
        ).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "notes/doc.md"
        assert rows[0][1] == original_mtime
        assert rows[0][2] == "stale body text"
        assert rows[0][3] == ""

        # Scan: should detect the file as changed (digest differs) and update once
        report = scan_class(tmp_path, DataClass.INTERNAL, idx)
        assert report.indexed == 1
        assert report.unchanged == 0
        assert report.removed == 0

        # Verify the digest stored is sha256 of the complete raw file bytes
        expected_digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
        row = idx.conn.execute(
            "SELECT digest FROM notes WHERE rel = ?", ("notes/doc.md",)
        ).fetchone()
        assert row[0] == expected_digest

        # Assert the stored body after scan matches the real note body
        _, expected_body, _ = split_front_matter(original_content)
        body_row = idx.conn.execute(
            "SELECT body FROM notes WHERE rel = ?", ("notes/doc.md",)
        ).fetchone()
        assert body_row[0] == expected_body

        # Subsequent scan must be unchanged
        report = scan_class(tmp_path, DataClass.INTERNAL, idx)
        assert report.indexed == 0
        assert report.unchanged == 1
        assert report.removed == 0

        # Prove the stale term is absent after the scan
        stale_after = idx.conn.execute(
            "SELECT rel FROM notes_fts WHERE notes_fts MATCH 'stale'"
        ).fetchall()
        assert len(stale_after) == 0

        # The search word from the note body must be visible
        search_result = idx.conn.execute(
            "SELECT rel FROM notes_fts WHERE notes_fts MATCH 'jumps'"
        ).fetchall()
        assert len(search_result) == 1
        assert search_result[0][0] == "notes/doc.md"

    def test_atomic_replace_same_length_different_word(self, tmp_path: Path) -> None:
        """Replace doc.md with same-length content, different word; assert state updates."""
        # First note: unique word "jumps"
        first_body = "The quick brown fox jumps"
        first_content = _note_content("Test Note", first_body, "2026-12-01")
        _make_vault(tmp_path, DataClass.INTERNAL, {"doc.md": first_content})

        # Record original mtime
        file_path = tmp_path / "internal" / "notes" / "doc.md"
        original_mtime_ns = os.stat(file_path).st_mtime_ns

        # Build old-schema index, insert matching row
        idx = _make_index_old(tmp_path, DataClass.INTERNAL)
        idx.conn.execute(
            "INSERT INTO notes (rel, type, title, body, mtime) VALUES (?, ?, ?, ?, ?)",
            ("notes/doc.md", "note", "Test Note", first_body, os.stat(file_path).st_mtime),
        )
        idx.migrate()
        idx.migrate()

        # After migrate: exactly one row for notes/doc.md with original mtime,
        # exact original stored body, and digest empty string.
        rows = idx.conn.execute(
            "SELECT rel, mtime, body, digest FROM notes WHERE rel = ?",
            ("notes/doc.md",),
        ).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "notes/doc.md"
        assert rows[0][1] == os.stat(file_path).st_mtime
        assert rows[0][2] == first_body
        assert rows[0][3] == ""

        # Scan to index the first note
        report = scan_class(tmp_path, DataClass.INTERNAL, idx)
        assert report.indexed == 1
        assert report.unchanged == 0
        assert report.removed == 0

        # Verify first word is present
        r = idx.conn.execute("SELECT rel FROM notes_fts WHERE notes_fts MATCH 'jumps'").fetchall()
        assert len(r) == 1

        # Second note: same byte length, different unique word "sleeps"
        second_body = "A lazy dog sleeps now too"
        assert len(first_body) == len(second_body)
        second_content = _note_content("Test Note", second_body, "2026-12-01")
        assert len(first_content) == len(second_content)

        # Write to a sibling temp file
        sibling = tmp_path / "internal" / "notes" / "doc_tmp.md"
        sibling.write_text(second_content, encoding="utf-8")

        # Restore the original mtime on the sibling
        os.utime(sibling, ns=(int(original_mtime_ns), int(original_mtime_ns)))

        # Atomic replace over doc.md
        os.replace(sibling, file_path)

        # Assert equal length and equal st_mtime_ns
        assert file_path.stat().st_size == len(second_content.encode())
        assert file_path.stat().st_mtime_ns == original_mtime_ns

        # Scan: count should update (digest differs despite same mtime)
        report = scan_class(tmp_path, DataClass.INTERNAL, idx)
        assert report.indexed == 1
        assert report.unchanged == 0
        assert report.removed == 0

        # Verify digest updated
        expected_digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
        row = idx.conn.execute(
            "SELECT digest FROM notes WHERE rel = ?", ("notes/doc.md",)
        ).fetchone()
        assert row[0] == expected_digest

        # Old word now absent
        r_old = idx.conn.execute(
            "SELECT rel FROM notes_fts WHERE notes_fts MATCH 'jumps'"
        ).fetchall()
        assert len(r_old) == 0

        # New word present
        r_new = idx.conn.execute(
            "SELECT rel FROM notes_fts WHERE notes_fts MATCH 'sleeps'"
        ).fetchall()
        assert len(r_new) == 1
        assert r_new[0][0] == "notes/doc.md"

        # Subsequent scan unchanged
        report = scan_class(tmp_path, DataClass.INTERNAL, idx)
        assert report.indexed == 0
        assert report.unchanged == 1
        assert report.removed == 0


class TestMigrateSourceHash:
    """Test: Index.migrate source matches the lead-reviewed hash."""

    def test_migrate_source_hash(self) -> None:
        """Index.migrate source sha256 equals the known reference hash."""
        source = inspect.getsource(Index.migrate).encode()
        digest = hashlib.sha256(source).hexdigest()
        assert digest == "7744588e7e3980f0d1aaa43f9b1a590dcf9337fb915a80ecc45f5815b1048a84"
