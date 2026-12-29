"""Tests for commit in the change journal."""

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import FOLDER, Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault

FIXED_AT = datetime(2025, 1, 1, 2, 12, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
EXPECTED_AT = "2024-12-31T20:42:30+00:00"
EXPECTED_ID_RE = re.compile(r"^chg-20241231-204230-[0-9a-f]{6}$")


def _write_note_raw(vault: Path, cls: DataClass, rel: str, data: bytes) -> None:
    """Write raw bytes directly to a note path on disk."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    parts = rel.rsplit("/", 1)
    if len(parts) == 2:
        (class_dir / parts[0]).mkdir(parents=True, exist_ok=True)
    filepath = class_dir / rel
    filepath.write_bytes(data)


class TestCommitCreateEmpty:
    """Test creating a note with empty text."""

    def test_create_empty_note(self, tmp_path: Path) -> None:
        """Create a new note with empty text."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/a.md"
        edits = (Edit(rel=rel, before=None, after=""),)
        done = journal.commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="edit",
            now=FIXED_AT,
        )
        assert done.state == "done"
        assert done.actor == "owner"
        assert done.kind == "edit"
        assert done.cls == cls
        assert done.action == ""
        assert done.undoes == ""
        assert done.at == EXPECTED_AT
        assert EXPECTED_ID_RE.fullmatch(done.id)
        assert len(done.edits) == 1
        assert done.edits[0].rel == rel
        assert done.edits[0].before is None
        assert done.edits[0].after == ""
        # Verify the note exists on disk with empty content
        class_dir = vault / layout.CLASS_DIRS[cls]
        note_path = class_dir / rel
        assert note_path.read_bytes() == b""
        # Verify the record was saved on disk
        record_path = vault / layout.SYSTEM / FOLDER / f"{done.id}.json"
        record_data = json.loads(record_path.read_bytes())
        assert record_data["state"] == "done"
        # Verify load returns the same change
        loaded = journal.load(vault, done.id)
        assert loaded.id == done.id
        assert loaded.at == done.at
        assert loaded.actor == done.actor
        assert loaded.kind == done.kind
        assert loaded.cls == done.cls
        assert loaded.edits == done.edits
        assert loaded.action == done.action
        assert loaded.undoes == done.undoes
        assert loaded.state == done.state


class TestCommitReplace:
    """Test replacing a note using non-ASCII and CRLF before and after."""

    def test_replace_note_non_ascii_crlf(self, tmp_path: Path) -> None:
        """Replace a note with non-ASCII and CRLF content."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/b.md"
        before_text = "hello\r\ncafé\r\n"
        after_text = "goodbye\r\nüber\r\n"
        _write_note_raw(vault, cls, rel, before_text.encode("utf-8"))
        edits = (Edit(rel=rel, before=before_text, after=after_text),)
        done = journal.commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="edit",
            now=FIXED_AT,
        )
        assert done.state == "done"
        assert len(done.edits) == 1
        assert done.edits[0].rel == rel
        assert done.edits[0].before == before_text
        assert done.edits[0].after == after_text
        # Verify the note on disk now has the new content
        class_dir = vault / layout.CLASS_DIRS[cls]
        note_path = class_dir / rel
        assert note_path.read_bytes() == after_text.encode("utf-8")
        # Verify load returns the same change
        loaded = journal.load(vault, done.id)
        assert loaded.edits[0].before == before_text
        assert loaded.edits[0].after == after_text


class TestCommitDelete:
    """Test deleting a note."""

    def test_delete_note(self, tmp_path: Path) -> None:
        """Delete an existing note."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/c.md"
        note_text = "to be deleted"
        _write_note_raw(vault, cls, rel, note_text.encode("utf-8"))
        edits = (Edit(rel=rel, before=note_text, after=None),)
        done = journal.commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="edit",
            now=FIXED_AT,
        )
        assert done.state == "done"
        assert len(done.edits) == 1
        assert done.edits[0].rel == rel
        assert done.edits[0].before == note_text
        assert done.edits[0].after is None
        # Verify the note no longer exists on disk
        class_dir = vault / layout.CLASS_DIRS[cls]
        note_path = class_dir / rel
        assert not note_path.exists()
        # Verify load returns the same change
        loaded = journal.load(vault, done.id)
        assert loaded.edits[0].before == note_text
        assert loaded.edits[0].after is None


class TestCommitMove:
    """Test moving a note via two edits to two paths."""

    def test_move_note(self, tmp_path: Path) -> None:
        """Move a note from one path to another via two edits."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        old_rel = "notes/a.md"
        new_rel = "notes/b.md"
        note_text = "moving content"
        _write_note_raw(vault, cls, old_rel, note_text.encode("utf-8"))
        edits = (
            Edit(rel=new_rel, before=None, after=note_text),
            Edit(rel=old_rel, before=note_text, after=None),
        )
        done = journal.commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="edit",
            now=FIXED_AT,
        )
        assert done.state == "done"
        assert len(done.edits) == 2
        # Verify order: new path first, old path second
        assert done.edits[0].rel == new_rel
        assert done.edits[0].before is None
        assert done.edits[0].after == note_text
        assert done.edits[1].rel == old_rel
        assert done.edits[1].before == note_text
        assert done.edits[1].after is None
        # Verify the new note exists
        class_dir = vault / layout.CLASS_DIRS[cls]
        new_path = class_dir / new_rel
        assert new_path.read_bytes() == note_text.encode("utf-8")
        # Verify the old note no longer exists
        old_path = class_dir / old_rel
        assert not old_path.exists()
        # Verify load returns the same change
        loaded = journal.load(vault, done.id)
        assert len(loaded.edits) == 2
        assert loaded.edits[0].rel == new_rel
        assert loaded.edits[0].before is None
        assert loaded.edits[1].rel == old_rel
        assert loaded.edits[1].after is None


class TestCommitTwentyCreations:
    """Test 20 distinct creations in one commit."""

    def test_twenty_creations(self, tmp_path: Path) -> None:
        """Create 20 distinct notes in one commit."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        edits: tuple[Edit, ...] = tuple(
            Edit(rel=f"notes/{chr(97 + i)}.md", before=None, after=f"content {i}")
            for i in range(20)
        )
        done = journal.commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="edit",
            now=FIXED_AT,
        )
        assert done.state == "done"
        assert len(done.edits) == 20
        for i, edit in enumerate(done.edits):
            assert edit.rel == f"notes/{chr(97 + i)}.md"
            assert edit.before is None
            assert edit.after == f"content {i}"
        # Verify all notes exist on disk
        class_dir = vault / layout.CLASS_DIRS[cls]
        for i in range(20):
            note_path = class_dir / f"notes/{chr(97 + i)}.md"
            assert note_path.read_bytes() == f"content {i}".encode()
        # Verify load returns the same change
        loaded = journal.load(vault, done.id)
        assert len(loaded.edits) == 20
        for i, edit in enumerate(loaded.edits):
            assert edit.rel == f"notes/{chr(97 + i)}.md"
            assert edit.after == f"content {i}"


class TestCommitOtherClassUntouched:
    """Verify other class remains untouched."""

    def test_other_class_untouched(self, tmp_path: Path) -> None:
        """Creating a note in PUBLIC does not touch INTERNAL."""
        vault = _build_vault(tmp_path)
        public_cls = DataClass.PUBLIC
        internal_cls = DataClass.INTERNAL
        rel = "notes/a.md"
        edits = (Edit(rel=rel, before=None, after="new note"),)
        # Assert the public note does not exist before commit
        public_class_dir = vault / layout.CLASS_DIRS[public_cls]
        note_path = public_class_dir / rel
        assert not note_path.exists()
        done = journal.commit(
            vault,
            public_cls,
            edits,
            actor="owner",
            kind="edit",
            now=FIXED_AT,
        )
        assert done.state == "done"
        # Verify INTERNAL class has no new files in notes folder
        internal_class_dir = vault / layout.CLASS_DIRS[internal_cls]
        internal_notes = list((internal_class_dir / "notes").glob("*.md"))
        assert len(internal_notes) == 0
        # Verify PUBLIC class has the new note
        public_class_dir = vault / layout.CLASS_DIRS[public_cls]
        note_path = public_class_dir / rel
        assert note_path.read_bytes() == b"new note"
