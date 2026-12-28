"""Synthetic offline contract tests for commit preconditions in the change journal."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _write_note(vault: Path, cls: DataClass, rel: str, text: str) -> None:
    """Write a note's text to disk at the given relative path."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    parts = rel.rsplit("/", 1)
    if len(parts) == 2:
        (class_dir / parts[0]).mkdir(parents=True, exist_ok=True)
    filepath = class_dir / rel
    filepath.write_text(text, encoding="utf-8")


def _read_note(vault: Path, cls: DataClass, rel: str) -> str | None:
    """Read a note's text from disk at the given relative path."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    filepath = class_dir / rel
    if not filepath.exists():
        return None
    return filepath.read_text(encoding="utf-8")


def _list_journal(vault: Path) -> list[str]:
    """List change record filenames in the journal folder."""
    journal_dir = vault / layout.SYSTEM / journal.FOLDER
    if not journal_dir.exists():
        return []
    return sorted(journal_dir.iterdir())


class TestCommitCreateExistsMatching:
    """Test commit when creating a note that already exists with matching text."""

    def test_create_existing_note_matching_text(self, tmp_path: Path) -> None:
        """Creating a note that already exists with matching before text raises Conflict."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/a.md"
        text = "hello world"
        _write_note(vault, cls, rel, text)
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (journal.Edit(rel=rel, before=None, after=text),)
        with pytest.raises(journal.ChangeConflictError) as exc_info:
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert (
            str(exc_info.value) == "The note changed or moved since then, so nothing was changed."
        )
        assert _read_note(vault, cls, rel) == text
        assert _list_journal(vault) == []

    def test_create_existing_note_different_text(self, tmp_path: Path) -> None:
        """Creating a note that already exists with different before text raises Conflict."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/a.md"
        existing = "existing content"
        _write_note(vault, cls, rel, existing)
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (journal.Edit(rel=rel, before=None, after="new content"),)
        with pytest.raises(journal.ChangeConflictError) as exc_info:
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert (
            str(exc_info.value) == "The note changed or moved since then, so nothing was changed."
        )
        assert _read_note(vault, cls, rel) == existing
        assert _list_journal(vault) == []


class TestCommitReplaceChangedNote:
    """Test commit when replacing a note that has been changed."""

    def test_replace_changed_note_raises_conflict(self, tmp_path: Path) -> None:
        """Replacing a note whose content changed since before raises Conflict."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/a.md"
        original = "original text"
        _write_note(vault, cls, rel, original)
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (journal.Edit(rel=rel, before=original, after="changed text"),)
        _write_note(vault, cls, rel, "modified by someone else")
        with pytest.raises(journal.ChangeConflictError) as exc_info:
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert (
            str(exc_info.value) == "The note changed or moved since then, so nothing was changed."
        )
        assert _read_note(vault, cls, rel) == "modified by someone else"
        assert _list_journal(vault) == []


class TestCommitRemoveMissingNote:
    """Test commit when removing a note that does not exist."""

    def test_remove_missing_note_raises_conflict(self, tmp_path: Path) -> None:
        """Removing a note that does not exist raises Conflict."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/a.md"
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (journal.Edit(rel=rel, before="some content", after=None),)
        with pytest.raises(journal.ChangeConflictError) as exc_info:
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert (
            str(exc_info.value) == "The note changed or moved since then, so nothing was changed."
        )
        assert _list_journal(vault) == []


class TestCommitMultipleEditsFinalConflict:
    """Test commit with multiple edits where the final edit conflicts."""

    def test_multiple_edits_final_conflict(self, tmp_path: Path) -> None:
        """Multiple edits succeed then the last one conflicts; nothing is committed."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel1 = "notes/a.md"
        rel2 = "notes/b.md"
        _write_note(vault, cls, rel1, "content a")
        _write_note(vault, cls, rel2, "content b")
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (
            journal.Edit(rel=rel1, before="content a", after="updated a"),
            journal.Edit(rel=rel2, before="content b", after="updated b"),
            journal.Edit(rel="notes/c.md", before="missing", after="new c"),
        )
        with pytest.raises(journal.ChangeConflictError) as exc_info:
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert (
            str(exc_info.value) == "The note changed or moved since then, so nothing was changed."
        )
        assert _read_note(vault, cls, rel1) == "content a"
        assert _read_note(vault, cls, rel2) == "content b"
        assert _list_journal(vault) == []


class TestCommitMultipleEditsMiddleConflict:
    """Test commit with multiple edits where a middle edit conflicts."""

    def test_multiple_edits_middle_conflict(self, tmp_path: Path) -> None:
        """A middle edit conflicts; all edits are rolled back."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel1 = "notes/a.md"
        rel2 = "notes/b.md"
        _write_note(vault, cls, rel1, "content a")
        _write_note(vault, cls, rel2, "content b")
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (
            journal.Edit(rel=rel1, before="content a", after="updated a"),
            journal.Edit(rel=rel2, before="wrong b", after="updated b"),
        )
        with pytest.raises(journal.ChangeConflictError) as exc_info:
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert (
            str(exc_info.value) == "The note changed or moved since then, so nothing was changed."
        )
        assert _read_note(vault, cls, rel1) == "content a"
        assert _read_note(vault, cls, rel2) == "content b"
        assert _list_journal(vault) == []


class TestCommitSymlinkedNotesDirectory:
    """Test commit with a symlinked notes directory."""

    def test_symlinked_notes_dir_raises(self, tmp_path: Path) -> None:
        """A symlinked notes/ directory causes an error that writes nothing."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        real_notes = tmp_path / "real_notes"
        real_notes.mkdir()
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.rmdir()
        notes_dir.symlink_to(real_notes)
        rel = "notes/a.md"
        _write_note(vault, cls, rel, "content a")
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (journal.Edit(rel=rel, before="content a", after="updated a"),)
        with pytest.raises((journal.ChangeError, OSError)):
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert _list_journal(vault) == []

    def test_symlinked_notes_dir_no_record(self, tmp_path: Path) -> None:
        """Even on error, no change record appears in the journal."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        real_notes = tmp_path / "real_notes"
        real_notes.mkdir()
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.rmdir()
        notes_dir.symlink_to(real_notes)
        rel = "notes/a.md"
        _write_note(vault, cls, rel, "content a")
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (journal.Edit(rel=rel, before="content a", after="updated a"),)
        with pytest.raises((journal.ChangeError, OSError)):
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert _list_journal(vault) == []


class TestCommitLinkedNoteLeaf:
    """Test commit with a hard-linked note (same inode on disk)."""

    def test_hard_linked_note_raises(self, tmp_path: Path) -> None:
        """A hard-linked note causes an error that writes nothing."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        real_note = notes_dir / "real.md"
        real_note.write_text("hardlinked content", encoding="utf-8")
        link_note = notes_dir / "linked.md"
        link_note.symlink_to(real_note)
        rel = "notes/linked.md"
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (journal.Edit(rel=rel, before="hardlinked content", after="updated linked"),)
        with pytest.raises((journal.ChangeError, OSError)):
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert _list_journal(vault) == []

    def test_hard_linked_note_no_record(self, tmp_path: Path) -> None:
        """Even on error, no change record appears in the journal."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        notes_dir = vault / layout.CLASS_DIRS[cls] / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        real_note = notes_dir / "real.md"
        real_note.write_text("hardlinked content", encoding="utf-8")
        link_note = notes_dir / "linked.md"
        link_note.symlink_to(real_note)
        rel = "notes/linked.md"
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        edits = (journal.Edit(rel=rel, before="hardlinked content", after="updated linked"),)
        with pytest.raises((journal.ChangeError, OSError)):
            journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
        assert _list_journal(vault) == []
