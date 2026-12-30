"""Roll back a visible note if the parent directory cannot sync."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault import changes as journal
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _utc_now() -> datetime:
    """A fixed aware UTC time for reproducibility."""
    return datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)


class TestRollbackOnParentSyncFailure:
    """Test that commit rolls back when the parent directory fsync fails."""

    def test_parent_sync_failure_triggers_rollback(self, tmp_path: Path) -> None:
        """Roll back a visible note if the parent directory cannot sync."""
        vault = _build_vault(tmp_path)
        internal_dir = vault / layout.CLASS_DIRS[DataClass.INTERNAL]
        notes_dir = internal_dir / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)

        rel = "notes/a.md"
        after_text = "hello world"
        now = _utc_now()

        edits = (journal.Edit(rel=rel, before=None, after=after_text),)

        # Track how many times os.fsync is called on the notes directory
        real_fsync = os.fsync
        notes_sync_count = 0
        first_notes_sync = True

        def fsync_wrapper(fd: int) -> None:
            nonlocal notes_sync_count, first_notes_sync
            dir_stat = os.stat(notes_dir)
            fd_stat = os.fstat(fd)
            if os.path.samestat(fd_stat, dir_stat):
                notes_sync_count += 1
                if first_notes_sync:
                    first_notes_sync = False
                    # First fsync of the notes directory: the note file should exist
                    note_path = notes_dir / "a.md"
                    assert note_path.exists(), (
                        "Note file should exist when first parent fsync fails"
                    )
                    with open(note_path) as f:
                        assert f.read() == after_text, "Note file should contain after_text"
                    raise OSError("parent sync failure")
            real_fsync(fd)

        original_fsync = os.fsync  # type: ignore[assignment]
        os.fsync = fsync_wrapper  # type: ignore[assignment]

        try:
            with pytest.raises(OSError):
                journal.commit(
                    vault,
                    DataClass.INTERNAL,
                    edits,
                    actor="owner",
                    kind="note",
                    now=now,
                )

            # Verify the failure was triggered exactly twice (before and after rollback)
            assert notes_sync_count == 2, (
                f"Expected exactly 2 notes-directory syncs, got {notes_sync_count}"
            )

            # Verify no file remains after rollback
            note_path = notes_dir / "a.md"
            assert not note_path.exists(), "No note file should remain after rollback"

            # Verify no temporary siblings in the notes directory
            for entry in notes_dir.iterdir():
                assert not entry.name.startswith("."), "No temporary files should remain"

            # Verify the changes folder exists but is empty after rollback
            changes_dir = vault / layout.SYSTEM / journal.FOLDER
            assert changes_dir.exists(), "Changes folder should exist after rollback"
            assert list(changes_dir.iterdir()) == [], (
                "Changes folder should be empty after rollback"
            )

        finally:
            os.fsync = original_fsync  # type: ignore[assignment]

    def test_public_commit_on_one_new_note(self, tmp_path: Path) -> None:
        """Test public commit on one new note only."""
        vault = _build_vault(tmp_path)
        public_dir = vault / layout.CLASS_DIRS[DataClass.PUBLIC]
        notes_dir = public_dir / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)

        rel = "notes/b.md"
        after_text = "public note"
        now = _utc_now()

        edits = (journal.Edit(rel=rel, before=None, after=after_text),)

        result = journal.commit(
            vault,
            DataClass.PUBLIC,
            edits,
            actor="owner",
            kind="note",
            now=now,
        )
        assert result.state == "done"
        note_path = notes_dir / "b.md"
        with open(note_path) as f:
            assert f.read() == after_text
        loaded = journal.load(vault, result.id)
        assert loaded == result
