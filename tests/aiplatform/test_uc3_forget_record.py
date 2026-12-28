"""Tests for forget in the change journal."""

import os
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.aivault import changes as journal
from aiplatform.aivault.changes import FOLDER, ChangeError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _make_note(vault: Path, cls: DataClass, rel: str, content: str) -> None:
    """Write a note file on disk."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    full_path = class_dir / rel
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(content, encoding="utf-8")


def test_forget_removes_record_json_and_keeps_note(tmp_path: Path) -> None:
    """journal.forget removes the record JSON but leaves the note bytes on disk."""
    vault = _build_vault(tmp_path)
    cls = DataClass.PUBLIC
    rel = "notes/a.md"
    note_content = "Hello world"
    _make_note(vault, cls, rel, note_content)
    note_path = vault / layout.CLASS_DIRS[cls] / rel
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
    edits = (journal.Edit(rel=rel, before=None, after=note_content),)
    change = journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
    record_path = vault / layout.SYSTEM / FOLDER / f"{change.id}.json"
    assert record_path.exists()
    assert note_path.read_text("utf-8") == note_content
    journal.forget(vault, change.id)
    assert not record_path.exists()
    assert note_path.read_text("utf-8") == note_content


def test_forget_load_raises_change_error(tmp_path: Path) -> None:
    """After forget, journal.load raises ChangeError with the exact message."""
    vault = _build_vault(tmp_path)
    cls = DataClass.PUBLIC
    rel = "notes/a.md"
    note_content = "Hello"
    _make_note(vault, cls, rel, note_content)
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
    edits = (journal.Edit(rel=rel, before=None, after=note_content),)
    change = journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
    journal.forget(vault, change.id)
    with pytest.raises(ChangeError) as exc_info:
        journal.load(vault, change.id)
    assert str(exc_info.value) == "That change isn't recorded."


def test_forget_corrupt_json_removable(tmp_path: Path) -> None:
    """A corrupt JSON regular file with a valid id is removable without parsing."""
    vault = _build_vault(tmp_path)
    cls = DataClass.PUBLIC
    rel = "notes/a.md"
    note_content = "Hello"
    _make_note(vault, cls, rel, note_content)
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
    edits = (journal.Edit(rel=rel, before=None, after=note_content),)
    change = journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
    change_id = change.id
    record_path = vault / layout.SYSTEM / FOLDER / f"{change_id}.json"
    record_path.write_text("corrupt data", encoding="utf-8")
    note_path = vault / layout.CLASS_DIRS[cls] / rel
    assert note_path.read_text("utf-8") == note_content
    journal.forget(vault, change_id)
    assert not record_path.exists()
    assert note_path.read_text("utf-8") == note_content


def test_forget_os_error_raises_with_none_cause(tmp_path: Path) -> None:
    """When os.unlink raises OSError, forget raises ChangeError with __cause__ is None."""
    vault = _build_vault(tmp_path)
    cls = DataClass.PUBLIC
    rel = "notes/a.md"
    note_content = "Hello"
    _make_note(vault, cls, rel, note_content)
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
    edits = (journal.Edit(rel=rel, before=None, after=note_content),)
    change = journal.commit(vault, cls, edits, actor="owner", kind="edit", now=now)
    change_id = change.id
    sentinel = Exception("synthetic sentinel")

    def _mock_unlink(path, *args, **kwargs):
        raise OSError("disk error") from sentinel

    original_unlink = os.unlink
    with patch.object(os, "unlink", side_effect=_mock_unlink):
        with pytest.raises(ChangeError) as exc_info:
            journal.forget(vault, change_id)
        assert str(exc_info.value) == "The record couldn't be removed."
        assert exc_info.value.__cause__ is None

    note_path = vault / layout.CLASS_DIRS[cls] / rel
    assert note_path.exists()
    assert note_path.read_text("utf-8") == note_content
    os.unlink = original_unlink
