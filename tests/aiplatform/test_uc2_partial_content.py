"""Tests for partial content handling in commit."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault import changes as journal
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout


def _build_vault(tmp_path: Path) -> Path:
    """Build a vault with _system and all class subfolders."""
    vault = tmp_path / "vault"
    vault.mkdir()
    system = vault / layout.SYSTEM
    system.mkdir()
    for cls in DataClass:
        class_dir = vault / layout.CLASS_DIRS[cls]
        class_dir.mkdir()
        for sub in layout.SUBDIRS[cls]:
            (class_dir / sub).mkdir()
    return vault


def _note_path(vault: Path) -> Path:
    """Return the path for the note under internal/notes."""
    return vault / layout.CLASS_DIRS[DataClass.INTERNAL] / "notes" / "a.md"


class TestPartialContent:
    """Verify partial note writes are cleaned up or preserved."""

    def test_partial_write_aborted_removes_note(self, tmp_path: Path) -> None:
        """When the note write is aborted, the unfinished note is removed."""
        vault = _build_vault(tmp_path)
        now = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)

        reached = {"count": 0}
        original = journal._write_all

        def patched(fd: int, data: bytes) -> None:
            if data == b"abcdef":
                reached["count"] += 1
                os.write(fd, b"abc")
                raise OSError("partial write")
            original(fd, data)

        journal._write_all = patched
        try:
            with pytest.raises(OSError):
                journal.commit(
                    vault,
                    DataClass.INTERNAL,
                    (journal.Edit("notes/a.md", None, "abcdef"),),
                    actor="owner",
                    kind="note",
                    now=now,
                )
            assert not _note_path(vault).exists(), "unfinished note should be removed"
            assert reached["count"] == 1
        finally:
            journal._write_all = original

    def test_partial_write_different_data_preserves_note(self, tmp_path: Path) -> None:
        """When different bytes are written, the note content remains intact."""
        vault = _build_vault(tmp_path)
        now = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)

        reached = {"count": 0}
        original = journal._write_all

        def patched(fd: int, data: bytes) -> None:
            if data == b"abcdef":
                reached["count"] += 1
                os.write(fd, b"ABC")
                raise OSError("partial write")
            original(fd, data)

        journal._write_all = patched
        try:
            with pytest.raises(OSError):
                journal.commit(
                    vault,
                    DataClass.INTERNAL,
                    (journal.Edit("notes/a.md", None, "abcdef"),),
                    actor="owner",
                    kind="note",
                    now=now,
                )
            assert _note_path(vault).exists(), "note should remain"
            assert _note_path(vault).read_bytes() == b"ABC", "note should contain ABC"
            assert reached["count"] == 1
        finally:
            journal._write_all = original
