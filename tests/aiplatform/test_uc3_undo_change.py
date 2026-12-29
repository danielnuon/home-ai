"""Tests for undo of a committed change in the change journal."""

from datetime import UTC, datetime

import pytest

from aiplatform.aivault import changes as journal
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault

TZ = UTC
NOW = datetime(2025, 6, 15, 10, 30, 0, tzinfo=TZ)


def _load_change(vault, change_id):
    """Load a change record from disk."""
    return journal.load(vault, change_id)


def _list_changes(vault):
    """List change record file names in the journal folder."""
    folder = vault / layout.SYSTEM / journal.FOLDER
    return sorted(f.name for f in folder.iterdir() if f.name.endswith(".json"))


def _create_note(vault, cls, rel, text):
    """Create a note file at the given relative path in the class folder."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    filepath = class_dir / rel
    filepath.parent.mkdir(parents=True, exist_ok=True)
    filepath.write_text(text, encoding="utf-8")


class TestUndoCreation:
    """Undo of a change that created a new note."""

    def test_undo_creates_note_back(self, tmp_path):
        """Undoing a creation puts the note text back on disk."""
        vault = _build_vault(tmp_path)
        rel = "notes/a.md"
        before_text = "original content"
        after_text = "new content"

        # Create the note first
        _create_note(vault, DataClass.PUBLIC, rel, before_text)

        # Commit a change that replaces the note
        edits = (journal.Edit(rel=rel, before=before_text, after=after_text),)
        change = journal.commit(
            vault,
            DataClass.PUBLIC,
            edits,
            actor="owner",
            kind="edit",
            now=NOW,
        )
        assert change.kind == "edit"
        assert change.state == "done"

        # Verify the note was replaced
        note_text = journal.read_note(vault, DataClass.PUBLIC, rel)
        assert note_text == after_text

        # Undo the change
        now2 = datetime(2025, 6, 15, 11, 0, 0, tzinfo=TZ)
        undo_change = journal.undo(vault, change.id, actor="owner", now=now2)
        assert undo_change.kind == "undo"
        assert undo_change.state == "done"
        assert undo_change.undoes == change.id

        # Verify the note text is back to original
        restored_text = journal.read_note(vault, DataClass.PUBLIC, rel)
        assert restored_text == before_text

        # Verify the first change record is now undone
        loaded = _load_change(vault, change.id)
        assert loaded.state == "undone"


class TestUndoReplacementCRLF:
    """Undo of a change that replaced a note with CRLF line endings."""

    def test_undo_restores_crlf_text(self, tmp_path):
        """Undoing a CRLF replacement restores the exact original bytes."""
        vault = _build_vault(tmp_path)
        rel = "notes/a.md"
        before = "line1\r\nline2\r\n"
        after = "replaced\r\n"

        class_dir = vault / layout.CLASS_DIRS[DataClass.PUBLIC]
        filepath = class_dir / rel
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_bytes(before.encode("utf-8"))

        edits = (journal.Edit(rel=rel, before=before, after=after),)
        change = journal.commit(
            vault,
            DataClass.PUBLIC,
            edits,
            actor="owner",
            kind="edit",
            now=NOW,
        )

        # Verify replacement
        note_bytes = (vault / layout.CLASS_DIRS[DataClass.PUBLIC] / rel).read_bytes()
        assert note_bytes == after.encode("utf-8")

        # Undo
        now2 = datetime(2025, 6, 15, 11, 0, 0, tzinfo=TZ)
        undo_change = journal.undo(vault, change.id, actor="owner", now=now2)
        assert undo_change.kind == "undo"
        assert undo_change.state == "done"
        assert undo_change.undoes == change.id

        # Verify exact restoration
        restored_bytes = (vault / layout.CLASS_DIRS[DataClass.PUBLIC] / rel).read_bytes()
        assert restored_bytes == before.encode("utf-8")


class TestUndoReplacementNonASCII:
    """Undo of a change that replaced a note with non-ASCII characters."""

    def test_undo_restores_non_ascii_text(self, tmp_path):
        """Undoing a non-ASCII replacement restores the exact original text."""
        vault = _build_vault(tmp_path)
        rel = "notes/a.md"
        before = "café résumé naïve\n"
        after = "replaced text\n"

        _create_note(vault, DataClass.PUBLIC, rel, before)

        edits = (journal.Edit(rel=rel, before=before, after=after),)
        change = journal.commit(
            vault,
            DataClass.PUBLIC,
            edits,
            actor="owner",
            kind="edit",
            now=NOW,
        )

        # Verify replacement
        note_text = journal.read_note(vault, DataClass.PUBLIC, rel)
        assert note_text == after

        # Undo
        now2 = datetime(2025, 6, 15, 11, 0, 0, tzinfo=TZ)
        undo_change = journal.undo(vault, change.id, actor="owner", now=now2)
        assert undo_change.kind == "undo"
        assert undo_change.state == "done"
        assert undo_change.undoes == change.id

        # Verify exact restoration
        restored_text = journal.read_note(vault, DataClass.PUBLIC, rel)
        assert restored_text == before


class TestUndoRemoval:
    """Undo of a change that removed a note."""

    def test_undo_restores_removed_note(self, tmp_path):
        """Undoing a removal puts the note back on disk."""
        vault = _build_vault(tmp_path)
        rel = "notes/a.md"
        note_text = "to be removed\n"

        _create_note(vault, DataClass.PUBLIC, rel, note_text)

        # Commit a change that removes the note
        edits = (journal.Edit(rel=rel, before=note_text, after=None),)
        change = journal.commit(
            vault,
            DataClass.PUBLIC,
            edits,
            actor="owner",
            kind="edit",
            now=NOW,
        )

        # Verify the note is gone
        assert journal.read_note(vault, DataClass.PUBLIC, rel) is None

        # Undo the change
        now2 = datetime(2025, 6, 15, 11, 0, 0, tzinfo=TZ)
        undo_change = journal.undo(vault, change.id, actor="owner", now=now2)
        assert undo_change.kind == "undo"
        assert undo_change.state == "done"
        assert undo_change.undoes == change.id

        # Verify the note is back
        restored_text = journal.read_note(vault, DataClass.PUBLIC, rel)
        assert restored_text == note_text


class TestUndoMove:
    """Undo of a two-edit move change (new note + removal of old)."""

    def test_undo_move_restores_both_notes(self, tmp_path):
        """Undoing a move puts both notes back in their original positions."""
        vault = _build_vault(tmp_path)
        old_rel = "notes/old.md"
        new_rel = "notes/new.md"
        old_text = "old location\n"
        new_text = "new location\n"

        _create_note(vault, DataClass.PUBLIC, old_rel, old_text)
        # new_rel was previously unused
        assert journal.read_note(vault, DataClass.PUBLIC, new_rel) is None

        # Commit a move: create new.md, remove old.md
        edits = (
            journal.Edit(rel=new_rel, before=None, after=new_text),
            journal.Edit(rel=old_rel, before=old_text, after=None),
        )
        change = journal.commit(
            vault,
            DataClass.PUBLIC,
            edits,
            actor="owner",
            kind="edit",
            now=NOW,
        )

        # Verify the move happened
        assert journal.read_note(vault, DataClass.PUBLIC, old_rel) is None
        assert journal.read_note(vault, DataClass.PUBLIC, new_rel) == new_text

        # Undo the move
        now2 = datetime(2025, 6, 15, 11, 0, 0, tzinfo=TZ)
        undo_change = journal.undo(vault, change.id, actor="owner", now=now2)
        assert undo_change.kind == "undo"
        assert undo_change.state == "done"
        assert undo_change.undoes == change.id

        # Verify both notes are restored
        assert journal.read_note(vault, DataClass.PUBLIC, old_rel) == old_text
        assert journal.read_note(vault, DataClass.PUBLIC, new_rel) is None


class TestSecondUndo:
    """A second undo of the original raises ChangeError."""

    def test_second_undo_raises(self, tmp_path):
        """Undoing an already-undone change raises the fixed sentence."""
        vault = _build_vault(tmp_path)
        rel = "notes/a.md"
        before_text = "original\n"
        after_text = "changed\n"

        _create_note(vault, DataClass.PUBLIC, rel, before_text)

        edits = (journal.Edit(rel=rel, before=before_text, after=after_text),)
        change = journal.commit(
            vault,
            DataClass.PUBLIC,
            edits,
            actor="owner",
            kind="edit",
            now=NOW,
        )

        # First undo succeeds
        now2 = datetime(2025, 6, 15, 11, 0, 0, tzinfo=TZ)
        journal.undo(vault, change.id, actor="owner", now=now2)

        # Second undo raises
        with pytest.raises(ValueError, match=r"That change was already undone."):
            journal.undo(vault, change.id, actor="owner", now=now2)


class TestRestrictedAndPublic:
    """A restricted note change and a public note with same path are independent."""

    def test_public_untouched_by_restricted_change(self, tmp_path):
        """A restricted change does not affect the public note at the same path."""
        vault = _build_vault(tmp_path)
        rel = "notes/a.md"
        public_text = "public note\n"
        restricted_text = "restricted note\n"
        restricted_after = "restricted changed\n"

        # Create both notes
        _create_note(vault, DataClass.PUBLIC, rel, public_text)
        _create_note(vault, DataClass.RESTRICTED, rel, restricted_text)

        # Commit a change on the restricted note
        rest_edits = (journal.Edit(rel=rel, before=restricted_text, after=restricted_after),)
        change = journal.commit(
            vault,
            DataClass.RESTRICTED,
            rest_edits,
            actor="owner",
            kind="edit",
            now=NOW,
        )

        # Verify restricted note changed
        assert journal.read_note(vault, DataClass.RESTRICTED, rel) == restricted_after

        # Verify public note is untouched
        assert journal.read_note(vault, DataClass.PUBLIC, rel) == public_text

        # Undo the restricted change
        now2 = datetime(2025, 6, 15, 11, 0, 0, tzinfo=TZ)
        undo_change = journal.undo(vault, change.id, actor="owner", now=now2)
        assert undo_change.kind == "undo"
        assert undo_change.state == "done"
        assert undo_change.undoes == change.id

        # Verify restricted note is restored
        assert journal.read_note(vault, DataClass.RESTRICTED, rel) == restricted_text

        # Verify public note is still untouched
        assert journal.read_note(vault, DataClass.PUBLIC, rel) == public_text
