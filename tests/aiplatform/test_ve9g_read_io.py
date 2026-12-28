"""Verify a mid-read OSError skips a note without publishing a partial index.

Regression: if ``os.read`` delivers only part of a note then raises ``OSError``,
the scanner must not leave any trace of the note in the index or problems table.
"""

import os
import sqlite3
from pathlib import Path

import pytest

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


def _make_index(root: Path, cls: DataClass) -> Index:
    """Create a migrated Index for the given class."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    return idx


def _note_content(title: str, body: str) -> str:
    """Return a valid note with front matter."""
    return f"---\ntype: note\ntitle: {title}\n---\n\n{body}\n"


class TestReadErrorNoPartialIndex:
    """Test: a mid-read OSError skips a note without publishing a partial index."""

    def test_mid_read_oserror_skips_note(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A truncated read with OSError must not index the bad note.

        Two notes exist: ``good.md`` (valid) and ``bad.md`` (valid).  Monkeypatch
        ``os.read`` so the first read on the bad file returns at most 29 bytes
        (truncating the front matter) and the second call raises ``OSError``.
        The scanner must skip the note exactly once, never count it as indexed,
        and leave no trace in the problems table or the notes table.
        """
        # Create two notes
        good_content = _note_content("Good Note", "good-body-text-unique-abc")
        bad_content = _note_content("Bad Note", "bad-body-text-unique-xyz")

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"good.md": good_content, "bad.md": bad_content},
        )

        index = _make_index(root, DataClass.INTERNAL)

        # Get the inode of the bad file before scanning
        notes_dir = root / "internal" / "notes"
        bad_path = notes_dir / "bad.md"
        bad_ino = bad_path.stat().st_ino

        call_count = [0]

        def patched_os_read(fd: int, nbytes: int) -> bytes:
            """Return at most 29 bytes on the bad fd, then raise on second call."""
            if os.fstat(fd).st_ino == bad_ino:
                call_count[0] += 1
                if call_count[0] == 1:
                    # First read: return at most 29 bytes (partial front matter)
                    return original_os_read(fd, min(nbytes, 29))
                # Second call: raise OSError with a sentinel
                raise OSError(5, "Input/output error")
            # Good file: normal read
            return original_os_read(fd, nbytes)

        original_os_read = os.read

        # Wrap only the scan in monkeypatch.context
        with monkeypatch.context() as mp:
            mp.setattr("os.read", patched_os_read)
            report = scan_class(root, DataClass.INTERNAL, index)
            assert call_count[0] == 2, f"Expected 2 calls, got {call_count[0]}"

        # Verify: bad note was skipped exactly once
        assert report.skipped == 1, f"Expected 1 skipped, got {report.skipped}"
        assert report.indexed == 1, f"Expected 1 indexed, got {report.indexed}"
        assert report.problems == 0, f"Expected 0 problems, got {report.problems}"

        # Verify: good note is indexed
        good_hits = index.search("good-body-text-unique-abc")
        assert len(good_hits) == 1, "Good note should be indexed"
        assert good_hits[0].rel == "notes/good.md"

        # Verify: bad note is NOT in the index
        bad_hits = index.search("bad-body-text-unique-xyz")
        assert len(bad_hits) == 0, "Bad note should not be indexed"

        # Verify: no problems for bad note
        problems = index.conn.execute("SELECT rel, message FROM problems").fetchall()
        assert len(problems) == 0, f"No problems expected, got {problems}"

        # Verify: no partial row in notes for bad note
        notes = index.conn.execute("SELECT rel FROM notes").fetchall()
        note_rels = {row[0] for row in notes}
        assert "notes/bad.md" not in note_rels, "Bad note must not be in notes table"

        # Verify: only good.md is indexed
        assert note_rels == {"notes/good.md"}, f"Only good.md indexed, got {note_rels}"

    def test_both_notes_present_without_patch(self, tmp_path: Path) -> None:
        """Re-run without patch: both notes should be present, one indexed."""
        good_content = _note_content("Good Note", "good-body-text-unique-abc")
        bad_content = _note_content("Bad Note", "bad-body-text-unique-xyz")

        root = _make_vault(
            tmp_path,
            DataClass.INTERNAL,
            {"good.md": good_content, "bad.md": bad_content},
        )

        index = _make_index(root, DataClass.INTERNAL)

        report = scan_class(root, DataClass.INTERNAL, index)

        # Both notes should be indexed
        assert report.indexed == 2, f"Expected 2 indexed, got {report.indexed}"

        # Both should be searchable
        good_hits = index.search("good-body-text-unique-abc")
        assert len(good_hits) == 1, "Good note should be indexed"

        bad_hits = index.search("bad-body-text-unique-xyz")
        assert len(bad_hits) == 1, "Bad note should be indexed too"

        # Verify both are in the notes table
        notes = index.conn.execute("SELECT rel FROM notes ORDER BY rel").fetchall()
        note_rels = {row[0] for row in notes}
        assert note_rels == {"notes/bad.md", "notes/good.md"}
