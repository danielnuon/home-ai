"""Tests for commit boundary behavior: failure before recording vs failed final mark."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import FOLDER, ChangeConflictError, ChangeError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _make_now() -> datetime:
    """A fixed timezone-aware datetime for deterministic ids."""
    return datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)


class TestCommitFailureBeforeRecording:
    """Case one: commit raises ChangeError for started; replacement leaves prior note intact."""

    def test_commit_raises_change_error_at_start(self, tmp_path: Path) -> None:
        """A ChangeError at the started phase leaves no record and the prior note intact."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/hello.md"
        note_path = vault / layout.CLASS_DIRS[cls] / rel
        note_path.parent.mkdir(parents=True, exist_ok=True)
        note_path.write_text("original text")

        edits = (journal.Edit(rel=rel, before="original text", after="new text"),)
        now = _make_now()

        original_save = journal.save

        def failing_save(root: Path, change: journal.Change) -> None:
            raise ChangeError("The change couldn't be recorded, so nothing was changed.")

        journal.save = failing_save
        try:
            with pytest.raises(ChangeError, match=r"The change couldn't be recorded"):
                journal.commit(
                    vault,
                    cls,
                    edits,
                    actor="owner",
                    kind="edit",
                    now=now,
                )
        finally:
            journal.save = original_save

        # The prior note must remain intact
        assert note_path.read_text() == "original text"

        # No record in the journal folder
        folder = vault / layout.SYSTEM / FOLDER
        json_files = list(folder.glob("*.json"))
        assert len(json_files) == 0

    def test_commit_raises_change_error_after_save(self, tmp_path: Path) -> None:
        """Commit saves started but raises ChangeError only for done; record stays started."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/hello.md"
        note_path = vault / layout.CLASS_DIRS[cls] / rel
        note_path.parent.mkdir(parents=True, exist_ok=True)
        note_path.write_text("original text")

        edits = (journal.Edit(rel=rel, before="original text", after="new text"),)
        now = _make_now()

        original_save = journal.save
        save_calls: list[str] = []

        def recording_save(root: Path, change: journal.Change) -> None:
            save_calls.append(change.state)
            if change.state == "done":
                raise ChangeError("The change couldn't be recorded, so nothing was changed.")
            return original_save(root, change)

        journal.save = recording_save
        try:
            result = journal.commit(
                vault,
                cls,
                edits,
                actor="owner",
                kind="edit",
                now=now,
            )
        finally:
            journal.save = original_save

        # The operation must not raise
        assert result is not None

        # All after bytes must remain in the note
        assert note_path.read_text() == "new text"

        # The saved record must be "started"
        folder = vault / layout.SYSTEM / FOLDER
        json_files = list(folder.glob("*.json"))
        assert len(json_files) == 1
        import json as _json

        with open(json_files[0]) as f:
            obj = _json.loads(f.read())
        assert obj["state"] == "started"

        # save was called with "started" first, then "done"
        assert save_calls == ["started", "done"]

    def test_commit_conflict_after_started(self, tmp_path: Path) -> None:
        """Edits the target file after saving started but before making a replacement."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/hello.md"
        note_path = vault / layout.CLASS_DIRS[cls] / rel
        note_path.parent.mkdir(parents=True, exist_ok=True)
        original_text = "original text"
        note_path.write_text(original_text)

        edits = (journal.Edit(rel=rel, before=original_text, after="new text"),)
        now = _make_now()

        original_save = journal.save
        save_calls: list[str] = []

        def recording_save(root: Path, change: journal.Change) -> None:
            save_calls.append(change.state)
            if change.state == "started":
                # After the record is saved as started, modify the note
                note_path.write_text("tampered text")
            return original_save(root, change)

        journal.save = recording_save
        try:
            with pytest.raises(ChangeConflictError):
                journal.commit(
                    vault,
                    cls,
                    edits,
                    actor="owner",
                    kind="edit",
                    now=now,
                )
        finally:
            journal.save = original_save

        # The outside text must be retained exactly as tampered
        assert note_path.read_text() == "tampered text"

        # Check that only the intended changes reach the filesystem
        # The note should not have been reverted to "new text"
        assert note_path.read_text() == "tampered text"
