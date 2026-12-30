"""Tests that invalid undo arguments cannot change notes or records."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import ChangeError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout

from .test_uc1a_read_and_save import _build_vault

_KNOWN_ACTOR = "owner"
_UNKNOWN_ACTOR = "unknown"
_KIND = "note"
_REL = "notes/a.md"
_NOW = datetime(2025, 6, 1, 12, 0, 0, tzinfo=UTC)
_CLS = DataClass.INTERNAL


def _make_note(vault: Path) -> None:
    """Create the note file that commit will work on."""
    note_path = vault / layout.CLASS_DIRS[_CLS] / _REL
    note_path.parent.mkdir(parents=True, exist_ok=True)
    note_path.write_text("original content\n")


def _commit_done(vault: Path) -> str:
    """Call commit to create a done record and return its change id."""
    change = journal.commit(
        vault,
        _CLS,
        edits=(journal.Edit(rel=_REL, before="original content\n", after="new content\n"),),
        actor=_KNOWN_ACTOR,
        kind=_KIND,
        now=_NOW,
    )
    return change.id


class TestUndoInvalidActor:
    """Undo with an unknown actor must raise ChangeError."""

    def test_unknown_actor_with_valid_now(self, tmp_path: Path) -> None:
        """Unknown actor with valid now raises ChangeError and leaves everything untouched."""
        vault = _build_vault(tmp_path)
        _make_note(vault)
        change_id = _commit_done(vault)

        original_text = vault / layout.CLASS_DIRS[_CLS] / _REL
        records_before = list((vault / layout.SYSTEM / journal.FOLDER).iterdir())

        assert original_text.read_text() == "new content\n"
        with pytest.raises(ChangeError):
            journal.undo(vault, change_id, actor=_UNKNOWN_ACTOR, now=_NOW)

        assert original_text.read_text() == "new content\n"
        records_after = list((vault / layout.SYSTEM / journal.FOLDER).iterdir())
        assert records_after == records_before

    def test_unknown_actor_with_naive_now(self, tmp_path: Path) -> None:
        """Unknown actor with naive now raises ChangeError."""
        vault = _build_vault(tmp_path)
        _make_note(vault)
        change_id = _commit_done(vault)
        naive_now = datetime(2025, 6, 1, 12, 0, 0)

        with pytest.raises(ChangeError):
            journal.undo(vault, change_id, actor=_UNKNOWN_ACTOR, now=naive_now)

    def test_unknown_actor_with_now_none(self, tmp_path: Path) -> None:
        """Unknown actor with now=None raises ChangeError."""
        vault = _build_vault(tmp_path)
        _make_note(vault)
        change_id = _commit_done(vault)

        with pytest.raises(ChangeError):
            journal.undo(vault, change_id, actor=_UNKNOWN_ACTOR, now=None)


class TestUndoNaiveNow:
    """Undo with a valid actor but naive now must raise ChangeError."""

    def test_valid_actor_naive_now(self, tmp_path: Path) -> None:
        """Valid actor with naive now raises ChangeError and leaves everything untouched."""
        vault = _build_vault(tmp_path)
        _make_note(vault)
        change_id = _commit_done(vault)

        original_text = vault / layout.CLASS_DIRS[_CLS] / _REL
        records_before = list((vault / layout.SYSTEM / journal.FOLDER).iterdir())

        naive_now = datetime(2025, 6, 1, 12, 0, 0)
        assert original_text.read_text() == "new content\n"

        with pytest.raises(ChangeError):
            journal.undo(vault, change_id, actor=_KNOWN_ACTOR, now=naive_now)

        assert original_text.read_text() == "new content\n"
        records_after = list((vault / layout.SYSTEM / journal.FOLDER).iterdir())
        assert records_after == records_before

    def test_valid_actor_now_none(self, tmp_path: Path) -> None:
        """Valid actor with now=None raises ChangeError and leaves everything untouched."""
        vault = _build_vault(tmp_path)
        _make_note(vault)
        change_id = _commit_done(vault)

        original_text = vault / layout.CLASS_DIRS[_CLS] / _REL
        assert original_text.read_text() == "new content\n"
        records_before = list((vault / layout.SYSTEM / journal.FOLDER).iterdir())

        with pytest.raises(ChangeError):
            journal.undo(vault, change_id, actor=_KNOWN_ACTOR, now=None)

        assert original_text.read_text() == "new content\n"
        records_after = list((vault / layout.SYSTEM / journal.FOLDER).iterdir())
        assert records_after == records_before


class TestForgetInvalidIds:
    """Forget with invalid change_id types must raise ChangeError, not TypeError."""

    def test_forget_with_int(self, tmp_path: Path) -> None:
        """Passing an int to forget raises ChangeError, never TypeError."""
        vault = _build_vault(tmp_path)
        with pytest.raises(ChangeError):
            journal.forget(vault, 42)

    def test_forget_with_none(self, tmp_path: Path) -> None:
        """Passing None to forget raises ChangeError, never TypeError."""
        vault = _build_vault(tmp_path)
        with pytest.raises(ChangeError):
            journal.forget(vault, None)


class TestForgetHardlink:
    """Forget on a hard-linked journal filename must raise ChangeError."""

    def test_forget_hardlinked_file(self, tmp_path: Path) -> None:
        """Forget on a journal file hard-linked to another regular file raises ChangeError."""
        vault = _build_vault(tmp_path)
        changes_dir = vault / layout.SYSTEM / journal.FOLDER
        changes_dir.mkdir(parents=True, exist_ok=True)

        change_id = "chg-20250101-000000-aaaaaa"
        record_path = changes_dir / f"{change_id}.json"
        record_path.write_text(
            '{"version": 1, "id": "'
            + change_id
            + '", "at": "2025-01-01T00:00:00+00:00", "actor": "owner", "kind": "note", "cls": "internal", "action": "", "undoes": "", "state": "started", "edits": []}'
        )

        link_path = vault / "hardlink_target.json"
        link_path.hardlink_to(record_path)

        assert record_path.exists()
        assert link_path.exists()

        with pytest.raises(ChangeError):
            journal.forget(vault, change_id)

        assert record_path.exists()
        assert link_path.exists()
        assert record_path.read_text() == link_path.read_text()
