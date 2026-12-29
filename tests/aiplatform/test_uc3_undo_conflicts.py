"""Tests for undo conflicts in the change journal."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import ChangeConflictError, Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout

from .test_uc1a_read_and_save import _build_vault, _write_note_raw

NOW = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)


def _make_note(cls: DataClass, vault: Path, rel: str, content: str) -> None:
    """Write a note file at the given path."""
    _write_note_raw(vault, cls, rel, content.encode("utf-8"))


class TestUndoConflictManualEdit:
    """Undo conflicts when a note was manually edited after a change."""

    def test_undo_conflicts_after_manual_edit(self, tmp_path: Path) -> None:
        """A manual edit to a replaced note causes ChangeConflictError on undo."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/a.md"
        original = "original content"
        edited = "edited content"

        # Create the original note
        _write_note_raw(vault, cls, rel, original.encode("utf-8"))

        # Commit an edit that replaces the note
        edits = (Edit(rel=rel, before=original, after="new content"),)
        change = journal.commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="edit",
            now=NOW,
        )

        # Now a third party manually edits the note (which now has "new content")
        _write_note_raw(vault, cls, rel, edited.encode("utf-8"))

        # Attempting to undo should fail because the note is no longer
        # what the undo expects (it expects "new content" but finds "edited content")
        with pytest.raises(ChangeConflictError):
            journal.undo(vault, change.id, actor="owner", now=NOW)

        # The note should still have the edited content (exact bytes)
        actual = (vault / layout.CLASS_DIRS[cls] / rel).read_bytes()
        assert actual == edited.encode("utf-8")

        # No extra journal record should have been created
        journal_folder = vault / layout.SYSTEM / journal.FOLDER
        records = sorted(journal_folder.glob("*.json"))
        assert len(records) == 1

        # The original record should still be in "done" state
        loaded = journal.load(vault, change.id)
        assert loaded.state == "done"
        assert loaded.kind == "edit"

    def test_undo_conflicts_after_manual_edit_internal(self, tmp_path: Path) -> None:
        """An internal capture note edited manually causes ChangeConflictError on undo."""
        vault = _build_vault(tmp_path)
        cls = DataClass.INTERNAL
        rel = "captures/a.md"
        original = "capture content"
        edited = "manually edited"

        # Path should be absent before committing
        capture_path = vault / layout.CLASS_DIRS[cls] / rel
        assert not capture_path.exists()

        # Commit a capture change
        edits = (Edit(rel=rel, before=None, after=original),)
        change = journal.commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="capture",
            now=NOW,
        )

        # Third party edits the capture note
        _write_note_raw(vault, cls, rel, edited.encode("utf-8"))

        # Undo should conflict
        with pytest.raises(ChangeConflictError):
            journal.undo(vault, change.id, actor="owner", now=NOW)

        # Note still has edited content
        actual = (vault / layout.CLASS_DIRS[cls] / rel).read_bytes()
        assert actual == edited.encode("utf-8")

        # Only one journal record, still done
        journal_folder = vault / layout.SYSTEM / journal.FOLDER
        records = sorted(journal_folder.glob("*.json"))
        assert len(records) == 1
        loaded = journal.load(vault, change.id)
        assert loaded.state == "done"


class TestUndoConflictMove:
    """Undo conflicts when a note was moved and recreated."""

    def test_undo_conflicts_after_move_and_recreate(self, tmp_path: Path) -> None:
        """Moving notes/a.md to notes/b.md and recreating a.md causes conflict."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        old_rel = "notes/a.md"
        new_rel = "notes/b.md"
        old_content = "content in a"
        recreated_content = "recreated a"

        # Create the original note at a.md
        _write_note_raw(vault, cls, old_rel, old_content.encode("utf-8"))

        # Commit a move: a.md -> b.md
        edits = (
            Edit(rel=new_rel, before=None, after=old_content),
            Edit(rel=old_rel, before=old_content, after=None),
        )
        change = journal.commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="edit",
            now=NOW,
        )

        # Third party recreates notes/a.md
        _write_note_raw(vault, cls, old_rel, recreated_content.encode("utf-8"))

        # Undo should conflict because a.md is no longer empty/missing
        with pytest.raises(ChangeConflictError):
            journal.undo(vault, change.id, actor="owner", now=NOW)

        # notes/a.md still has the recreated content
        actual = (vault / layout.CLASS_DIRS[cls] / old_rel).read_bytes()
        assert actual == recreated_content.encode("utf-8")

        # notes/b.md still has the moved content
        b_actual = (vault / layout.CLASS_DIRS[cls] / new_rel).read_bytes()
        assert b_actual == old_content.encode("utf-8")

        # No extra journal record
        journal_folder = vault / layout.SYSTEM / journal.FOLDER
        records = sorted(journal_folder.glob("*.json"))
        assert len(records) == 1

        # Original record still done
        loaded = journal.load(vault, change.id)
        assert loaded.state == "done"
        assert loaded.kind == "edit"


class TestUndoCaptureThenFile:
    """Undoing a capture that was filed as a note."""

    def test_undo_capture_conflicts_until_filing_undo(self, tmp_path: Path) -> None:
        """Create captures/a.md via capture commit, move to notes/a.md via file commit.
        Undoing capture must conflict until after undoing the filing.
        Then undo capture successfully with both paths absent.
        """
        vault = _build_vault(tmp_path)
        cls = DataClass.INTERNAL
        capture_rel = "captures/a.md"
        note_rel = "notes/a.md"
        content = "capture note content"

        # Step 1: Commit a capture that creates captures/a.md
        capture_edits = (Edit(rel=capture_rel, before=None, after=content),)
        capture_change = journal.commit(
            vault,
            cls,
            capture_edits,
            actor="owner",
            kind="capture",
            now=NOW,
        )

        # Step 2: Commit a file that moves it to notes/a.md
        file_edits = (
            Edit(rel=note_rel, before=None, after=content),
            Edit(rel=capture_rel, before=content, after=None),
        )
        file_change = journal.commit(
            vault,
            cls,
            file_edits,
            actor="owner",
            kind="file",
            now=NOW,
        )

        # Verify both records exist and are done
        journal_folder = vault / layout.SYSTEM / journal.FOLDER
        records = sorted(journal_folder.glob("*.json"))
        assert len(records) == 2

        # Undoing the capture should conflict: captures/a.md is gone
        # (it was moved to notes/a.md), so the undo expects it to exist
        # but it doesn't.
        with pytest.raises(ChangeConflictError):
            journal.undo(vault, capture_change.id, actor="owner", now=NOW)

        # The note should still exist at notes/a.md
        note_path = vault / layout.CLASS_DIRS[cls] / note_rel
        assert note_path.read_bytes() == content.encode("utf-8")

        # Undo the filing first
        journal.undo(vault, file_change.id, actor="owner", now=NOW)

        # After undoing filing: captures/a.md should exist (restored),
        # notes/a.md should be gone
        assert not note_path.exists()
        capture_path = vault / layout.CLASS_DIRS[cls] / capture_rel
        assert capture_path.read_bytes() == content.encode("utf-8")

        # Now undo the capture: captures/a.md should be removed
        journal.undo(vault, capture_change.id, actor="owner", now=NOW)

        # Both paths should be absent
        assert not note_path.exists()
        assert not capture_path.exists()

        # The original capture record should be "undone"
        loaded = journal.load(vault, capture_change.id)
        assert loaded.state == "undone"

        # After both undos at the END ONLY, count 4 because each successful undo
        # creates its own history record
        records = sorted(journal_folder.glob("*.json"))
        assert len(records) == 4

        # The two undo records reference exactly the two original ids
        undo_ids = {journal.load(vault, p.stem).id for p in records}
        assert capture_change.id in undo_ids
        assert file_change.id in undo_ids

        # Both originals are undone
        loaded_capture = journal.load(vault, capture_change.id)
        assert loaded_capture.state == "undone"
        loaded_file = journal.load(vault, file_change.id)
        assert loaded_file.state == "undone"

    def test_undo_capture_conflicts_until_filing_undo_restricted(self, tmp_path: Path) -> None:
        """Same scenario but with restricted class to verify class handling."""
        vault = _build_vault(tmp_path)
        cls = DataClass.RESTRICTED
        capture_rel = "drafts/a.md"
        note_rel = "notes/a.md"
        content = "restricted capture"

        # Step 1: Commit a capture
        capture_edits = (Edit(rel=capture_rel, before=None, after=content),)
        capture_change = journal.commit(
            vault,
            cls,
            capture_edits,
            actor="owner",
            kind="draft",
            now=NOW,
        )

        # Step 2: Commit a file move
        file_edits = (
            Edit(rel=note_rel, before=None, after=content),
            Edit(rel=capture_rel, before=content, after=None),
        )
        file_change = journal.commit(
            vault,
            cls,
            file_edits,
            actor="owner",
            kind="file",
            now=NOW,
        )

        # Undo capture while filing is still in place -> conflict
        with pytest.raises(ChangeConflictError):
            journal.undo(vault, capture_change.id, actor="owner", now=NOW)

        # Undo filing
        journal.undo(vault, file_change.id, actor="owner", now=NOW)

        # Undo capture
        journal.undo(vault, capture_change.id, actor="owner", now=NOW)

        # Both paths absent
        note_path = vault / layout.CLASS_DIRS[cls] / note_rel
        capture_path = vault / layout.CLASS_DIRS[cls] / capture_rel
        assert not note_path.exists()
        assert not capture_path.exists()

        # Capture record is undone
        loaded = journal.load(vault, capture_change.id)
        assert loaded.state == "undone"
