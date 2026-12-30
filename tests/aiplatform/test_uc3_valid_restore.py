"""Tests for undo and restore in the change journal."""

from datetime import UTC, datetime
from pathlib import Path

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import Change, Edit
from aiplatform.tool_server.identity import DataClass
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _now() -> datetime:
    """A fixed aware UTC time for deterministic test records."""
    return datetime(2025, 6, 15, 12, 0, 0, tzinfo=UTC)


class TestUndoNoteCreation:
    """Undo records can revive a prior change."""

    def test_undo_note_creation_restores_original(self, tmp_path: Path) -> None:
        """Commit a note creation, undo it, and verify the original record is undone."""
        vault = _build_vault(tmp_path)
        now = _now()
        cls = DataClass.INTERNAL
        rel = "notes/a.md"
        text = "hello world"

        # Commit: create the note
        edits = (Edit(rel=rel, before=None, after=text),)
        change = journal.commit(vault, cls, edits, actor="owner", kind="note", now=now)

        # Undo the creation
        undo_change = journal.undo(vault, change.id, actor="owner", now=now)

        # The undo record should reference the original change
        assert undo_change.undoes == change.id
        assert undo_change.kind == "undo"

        # The original change should now be in "undone" state
        original = journal.load(vault, change.id)
        assert original.state == "undone"

    def test_forget_undo_record_leaves_original_undone(self, tmp_path: Path) -> None:
        """Forget the undo record, leaving the original undone."""
        vault = _build_vault(tmp_path)
        now = _now()
        cls = DataClass.INTERNAL
        rel = "notes/a.md"
        text = "hello world"

        # Commit and undo
        edits = (Edit(rel=rel, before=None, after=text),)
        change = journal.commit(vault, cls, edits, actor="owner", kind="note", now=now)
        undo_change = journal.undo(vault, change.id, actor="owner", now=now)

        # Forget the undo record
        journal.forget(vault, undo_change.id)

        # Original should still be undone
        original = journal.load(vault, change.id)
        assert original.state == "undone"

    def test_ordinary_change_with_undoes_reference(self, tmp_path: Path) -> None:
        """Create an ordinary change with undoes=original.id, then undo it."""
        vault = _build_vault(tmp_path)
        now = _now()
        cls = DataClass.INTERNAL
        rel = "notes/a.md"
        text = "hello world"
        note_path = vault / "internal" / rel

        # Commit: create the note (original change)
        edits = (Edit(rel=rel, before=None, after=text),)
        original = journal.commit(vault, cls, edits, actor="owner", kind="note", now=now)

        # Undo the creation
        journal.undo(vault, original.id, actor="owner", now=now)

        # Create a synthetic ordinary change that recreates the note, with undoes=original.id
        now2 = _now()
        synthetic_edits = (Edit(rel=rel, before=None, after=text),)
        synthetic = Change(
            id=f"chg-{now2.strftime('%Y%m%d')}-{now2.strftime('%H%M%S')}-bbbbbb",
            at=now2.isoformat(),
            actor="owner",
            kind="note",
            cls=cls,
            edits=synthetic_edits,
            undoes=original.id,
            state="started",
        )

        # Save the synthetic change record
        journal.save(vault, synthetic)

        # Now undo this ordinary (synthetic) change
        journal.undo(vault, synthetic.id, actor="owner", now=now2)

        # The original unrelated record should still be undone
        original_after = journal.load(vault, original.id)
        assert original_after.state == "undone"

        # The note should be missing (removed by undo of synthetic)
        assert not note_path.exists()

    def test_unrelated_change_does_not_affect_original(self, tmp_path: Path) -> None:
        """An unrelated change must not make the original change done."""
        vault = _build_vault(tmp_path)
        now = _now()
        cls = DataClass.INTERNAL
        rel = "notes/a.md"
        text = "hello world"

        # Commit: create the note (original change)
        edits = (Edit(rel=rel, before=None, after=text),)
        original = journal.commit(vault, cls, edits, actor="owner", kind="note", now=now)

        # Undo the creation
        journal.undo(vault, original.id, actor="owner", now=now)

        # Create and commit an unrelated change (different path)
        now2 = _now()
        rel2 = "notes/b.md"
        text2 = "other note"
        unrelated_edits = (Edit(rel=rel2, before=None, after=text2),)
        unrelated = journal.commit(
            vault, cls, unrelated_edits, actor="owner", kind="note", now=now2
        )

        # Undo the unrelated change
        journal.undo(vault, unrelated.id, actor="owner", now=now2)

        # The original record should still be undone, not made done
        original_after = journal.load(vault, original.id)
        assert original_after.state == "undone"
