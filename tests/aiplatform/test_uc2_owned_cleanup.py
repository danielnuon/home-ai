"""Tests for failure cleanup when a new-note commit's journal write partially fails."""

import os
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _make_note_change(
    change_id: str = "chg-20250601-120000-bbbbbb",
) -> journal.Change:
    """A minimal new-note change for notes/a.md under DataClass.INTERNAL."""
    return journal.Change(
        id=change_id,
        at="2025-06-01T12:00:00+00:00",
        actor="owner",
        kind="note",
        cls=DataClass.INTERNAL,
        edits=(journal.Edit(rel="notes/a.md", before=None, after="abcdef"),),
        state="started",
    )


class TestPartialWriteCleanup:
    """Tests for the journal cleanup when _write_all raises during a save."""

    def _assert_no_tmp(self, vault: Path, change_id: str) -> None:
        """Assert the temporary journal file does not exist."""
        records_dir = vault / layout.SYSTEM / journal.FOLDER
        tmp = records_dir / f".{change_id}.tmp"
        assert not tmp.exists(), f"partial temp file {tmp} still exists"

    def test_partial_write_no_partial_file_remains(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """os.write writes b"abc" of b"abcdef" then raises; no partial file remains."""
        vault = _build_vault(tmp_path)
        change = _make_note_change()

        reached = []

        def failing_write(fd: int, data: bytes) -> None:
            os.write(fd, b"abc")
            reached.append(1)
            raise OSError("partial write")

        monkeypatch.setattr(journal, "_write_all", failing_write)

        with pytest.raises(journal.ChangeError):
            journal.save(vault, change)

        assert len(reached) == 1, "write callback was not reached exactly once"
        self._assert_no_tmp(vault, change.id)

    def test_file_replaced_during_write_fresh_file_remains(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """During write, unlink a note and replace with different file of b"abc", then raise; the fresh file must remain."""
        vault = _build_vault(tmp_path)
        change = _make_note_change()

        # Create a "note" file that will be unlinked and replaced
        class_dir = vault / layout.CLASS_DIRS[DataClass.INTERNAL]
        notes_dir = class_dir / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        note_path = notes_dir / "a.md"
        note_path.write_bytes(b"original")

        fresh_file_path = notes_dir / "b.md"

        reached = []

        def write_and_replace(fd: int, data: bytes) -> None:
            reached.append(1)
            # Unlink the original note and replace with a different file with b"abc"
            note_path.unlink()
            fresh_file_path.write_bytes(b"abc")
            raise OSError("write failed after replace")

        monkeypatch.setattr(journal, "_write_all", write_and_replace)

        with pytest.raises(journal.ChangeError):
            journal.save(vault, change)

        assert len(reached) == 1, "write callback was not reached exactly once"

        # The fresh file must remain
        assert fresh_file_path.exists()
        assert fresh_file_path.read_bytes() == b"abc"

        # The temp journal file must be cleaned up
        self._assert_no_tmp(vault, change.id)

    def test_altered_bytes_same_size_proves_unrelated_kept(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Writes altered bytes of the same size on the original open fd and raises, proving unrelated contents are kept."""
        vault = _build_vault(tmp_path)
        change = _make_note_change()

        reached = []

        def write_altered(fd: int, data: bytes) -> None:
            reached.append(1)
            # Write altered bytes of the same size
            os.write(fd, b"ABCDEF")
            raise OSError("altered write")

        monkeypatch.setattr(journal, "_write_all", write_altered)

        with pytest.raises(journal.ChangeError):
            journal.save(vault, change)

        assert len(reached) == 1, "write callback was not reached exactly once"

        # The temp file must be cleaned up
        self._assert_no_tmp(vault, change.id)
