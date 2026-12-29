"""Tests for refusing undo of a partially applied move when an unrelated file occupies its destination."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault.changes import FOLDER, Change, ChangeConflictError, Edit, save
from aiplatform.aivault.changes import undo as journal_undo
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout


def _build_vault(tmp_path: Path) -> Path:
    """Build a vault with _system and all class subfolders."""
    vault = tmp_path / "vault"
    vault.mkdir()
    system = vault / layout.SYSTEM
    system.mkdir()
    for cls in DataClass:
        class_dir = vault / layout.CLASS_DIRS[cls]
        class_dir.mkdir()
        for sub in layout.SUBDIRS[cls]:
            (class_dir / sub).mkdir()
    return vault


def _write_note_raw(vault: Path, cls: DataClass, rel: str, data: bytes) -> None:
    """Write raw bytes directly to a note path on disk."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    parts = rel.rsplit("/", 1)
    if len(parts) == 2:
        (class_dir / parts[0]).mkdir(parents=True, exist_ok=True)
    filepath = class_dir / rel
    filepath.write_bytes(data)


class TestPartialGuard:
    """Tests for refusing undo of a partially applied move."""

    def test_undo_raises_change_conflict_when_new_file_differs(self, tmp_path: Path) -> None:
        """Undo raises ChangeConflictError when new file has different content."""
        vault = _build_vault(tmp_path)
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        change_id = "chg-20250101-120000-aaaaaa"

        edits = (
            Edit(rel="notes/new.md", before=None, after="ORIGINAL"),
            Edit(rel="notes/old.md", before="ORIGINAL", after=None),
        )
        change = Change(
            id=change_id,
            at=now.isoformat(),
            actor="owner",
            kind="edit",
            cls=DataClass.PUBLIC,
            edits=edits,
            state="started",
        )

        # Save the change record
        save(vault, change)

        # Simulate partial application: old.md still has ORIGINAL (removal never done)
        _write_note_raw(vault, DataClass.PUBLIC, "notes/old.md", b"ORIGINAL")
        # new.md has different handmade content (edit was done with different content)
        _write_note_raw(vault, DataClass.PUBLIC, "notes/new.md", b"DIFFERENT")

        # Verify file contents before undo
        old_content = (vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes/old.md").read_text()
        new_content = (vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes/new.md").read_text()
        assert old_content == "ORIGINAL"
        assert new_content == "DIFFERENT"

        # Undo should raise ChangeConflictError
        with pytest.raises(ChangeConflictError, match=r"The note changed or moved since then"):
            journal_undo(vault, change_id, actor="owner", now=now)

        # Both files must be left untouched
        assert (
            vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes/old.md"
        ).read_text() == "ORIGINAL"
        assert (
            vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes/new.md"
        ).read_text() == "DIFFERENT"

        # The original record remains started with exact edits
        with open(vault / layout.SYSTEM / FOLDER / f"{change_id}.json") as f:
            obj = json.loads(f.read())
        assert obj["state"] == "started"
        assert len(obj["edits"]) == 2
        assert obj["edits"][0] == {"rel": "notes/new.md", "before": None, "after": "ORIGINAL"}
        assert obj["edits"][1] == {"rel": "notes/old.md", "before": "ORIGINAL", "after": None}

        # No extra journal files or temp names
        journal_files = [
            f for f in (vault / layout.SYSTEM / FOLDER).iterdir() if not f.name.startswith(".")
        ]
        assert len(journal_files) == 1
        assert journal_files[0].name == f"{change_id}.json"
