"""Tests for undoing a partial move recorded before all edits ran."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault import changes as journal
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault, _make_change

NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)


def test_undo_partial_move_removes_only_new_note(tmp_path: Path) -> None:
    """Undo a partial move: only the new note is removed, old note stays."""
    vault = _build_vault(tmp_path)
    cls = DataClass.PUBLIC
    edits = (
        journal.Edit(rel="notes/new.md", before=None, after="new text"),
        journal.Edit(rel="notes/old.md", before="old text", after=None),
    )
    change = _make_change(cls=cls, edits=edits)
    journal.save(vault, change)

    # Arrange both files present with their exact texts
    class_dir = vault / layout.CLASS_DIRS[cls]
    (class_dir / "notes/new.md").write_text("new text")
    (class_dir / "notes/old.md").write_text("old text")

    # Undo the change
    undo_change = journal.undo(vault, change.id, actor="owner", now=NOW)

    # Assert returned undo contains only the one reverse edit
    assert len(undo_change.edits) == 1
    assert undo_change.edits[0].rel == "notes/new.md"
    assert undo_change.edits[0].before == "new text"
    assert undo_change.edits[0].after is None

    # Assert first record undone
    loaded = journal.load(vault, change.id)
    assert loaded.state == "undone"

    # Assert new note removed, old note untouched
    assert not (class_dir / "notes/new.md").exists()
    assert (class_dir / "notes/old.md").read_text() == "old text"

    # Two records: the undone original and the new undo record
    folder = vault / layout.SYSTEM / journal.FOLDER
    files = [f for f in folder.iterdir() if not f.name.startswith(".")]
    assert len(files) == 2
    names = {f.name for f in files}
    assert names == {f"{change.id}.json", f"{undo_change.id}.json"}

    # The undo record has state "done" and undoes the original change
    loaded_undo = journal.load(vault, undo_change.id)
    assert loaded_undo.state == "done"
    assert loaded_undo.undoes == change.id


def test_undo_no_new_note_is_noop(tmp_path: Path) -> None:
    """Without creating the new note, undo is a no-op; original becomes undone."""
    vault = _build_vault(tmp_path)
    cls = DataClass.PUBLIC
    edits = (
        journal.Edit(rel="notes/new.md", before=None, after="new text"),
        journal.Edit(rel="notes/old.md", before="old text", after=None),
    )
    change = _make_change(cls=cls, edits=edits)
    journal.save(vault, change)

    # Only create the old note; do NOT create the new note
    class_dir = vault / layout.CLASS_DIRS[cls]
    (class_dir / "notes/old.md").write_text("old text")

    # Undo the change
    undo_change = journal.undo(vault, change.id, actor="owner", now=NOW)

    # Original becomes undone, return same id in that state
    assert undo_change.id == change.id
    assert undo_change.state == "undone"

    # One record only in the journal
    folder = vault / layout.SYSTEM / journal.FOLDER
    files = [f for f in folder.iterdir() if not f.name.startswith(".")]
    assert len(files) == 1
    assert files[0].name == f"{change.id}.json"

    # Old note remains untouched
    assert (class_dir / "notes/old.md").read_text() == "old text"


def test_undo_divergent_note_raises_conflict(tmp_path: Path) -> None:
    """A divergent third value instead requires a conflict and no further changes."""
    vault = _build_vault(tmp_path)
    cls = DataClass.PUBLIC
    edits = (
        journal.Edit(rel="notes/new.md", before=None, after="new text"),
        journal.Edit(rel="notes/old.md", before="old text", after=None),
    )
    change = _make_change(cls=cls, edits=edits)
    journal.save(vault, change)

    # Arrange both files present, but old note has diverged
    class_dir = vault / layout.CLASS_DIRS[cls]
    (class_dir / "notes/new.md").write_text("new text")
    (class_dir / "notes/old.md").write_text("diverged text")

    # Undo should raise a conflict
    with pytest.raises(journal.ChangeConflictError):
        journal.undo(vault, change.id, actor="owner", now=NOW)

    # No further changes: both files still present
    assert (class_dir / "notes/new.md").read_text() == "new text"
    assert (class_dir / "notes/old.md").read_text() == "diverged text"

    # Original record still in started state
    loaded = journal.load(vault, change.id)
    assert loaded.state == "started"
