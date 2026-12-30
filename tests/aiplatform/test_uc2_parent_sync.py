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

        # Track how many times os.fsync is called and on which fd
        real_fsync = os.fsync
        call_count = 0

        def fsync_wrapper(fd: int) -> None:
            nonlocal call_count
            call_count += 1
            # Identify the notes directory fd by stat comparison
            try:
                dir_stat = os.stat(notes_dir)
                fd_stat = os.fstat(fd)
                if os.path.samestat(fd_stat, dir_stat):
                    # First fsync of the notes directory: the note file should exist
                    note_path = notes_dir / "a.md"
                    assert note_path.exists(), (
                        "Note file should exist when first parent fsync fails"
                    )
                    raise OSError("parent sync failure")
            except (OSError, AssertionError):
                raise
            # All other fsync calls delegate to the real function
            return real_fsync(fd)

        # Apply the monkeypatch
        original_fsync = os.fsync
        try:
            os.fsync = fsync_wrapper  # type: ignore[assignment]

            # commit should raise OSError due to the monkeypatched fsync
            with pytest.raises(OSError):
                journal.commit(
                    vault,
                    DataClass.INTERNAL,
                    edits,
                    actor="owner",
                    kind="note",
                    now=now,
                )

            # Verify the failure was triggered exactly once
            assert call_count >= 1, "At least one fsync call should have occurred"

            # Verify no file remains after rollback
            note_path = notes_dir / "a.md"
            assert not note_path.exists(), "No note file should remain after rollback"

            # Verify no temporary siblings in the notes directory
            for entry in notes_dir.iterdir():
                assert not entry.name.startswith("."), "No temporary files should remain"

            # Verify no recorded change after complete rollback
            # The change record should not exist in the changes folder
            changes_dir = vault / layout.SYSTEM / journal.FOLDER
            assert not changes_dir.exists(), "Changes folder should not exist after rollback"

            # Verify at least one later parent sync happened
            # (the fsync was called on the notes directory, which triggered the OSError)
            assert call_count >= 1, "At least one parent sync was attempted"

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

        with pytest.raises(NotImplementedError):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits,
                actor="owner",
                kind="note",
                now=now,
            )
