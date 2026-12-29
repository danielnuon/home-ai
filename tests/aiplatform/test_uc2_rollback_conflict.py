"""Tests for rollback with a concurrent edit during partial change."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _write_note_raw(vault: Path, cls: DataClass, rel: str, data: bytes) -> None:
    """Write raw bytes directly to a note path on disk."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    parts = rel.rsplit("/", 1)
    if len(parts) == 2:
        (class_dir / parts[0]).mkdir(parents=True, exist_ok=True)
    filepath = class_dir / rel
    filepath.write_bytes(data)


class TestRollbackConflict:
    """Tests for rollback when an edit fails with a concurrent modification."""

    def test_rollback_preserves_intervening_edit(  # noqa: PLR0915
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A concurrent write survives when the removal raises OSError."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)

        # Set up existing notes
        _write_note_raw(vault, cls, "notes/b.md", b"original b")
        _write_note_raw(vault, cls, "notes/c.md", b"original c")
        _write_note_raw(vault, cls, "notes/d.md", b"original d")

        edits = (
            journal.Edit(rel="notes/a.md", before=None, after="new a"),
            journal.Edit(rel="notes/b.md", before="original b", after="updated b"),
            journal.Edit(rel="notes/c.md", before="original c", after="updated c"),
            journal.Edit(rel="notes/d.md", before="original d", after=None),
        )

        # Verify no existing records and that a.md does not exist
        folder = vault / layout.SYSTEM / journal.FOLDER
        if folder.exists():
            files = [f for f in folder.iterdir() if not f.name.startswith(".")]
        else:
            files = []
        assert len(files) == 0

        a_path = vault / layout.CLASS_DIRS[cls] / "notes/a.md"
        assert not a_path.exists()

        # Capture real_apply and wrap journal._apply_edit
        real_apply = journal._apply_edit

        def injected(root, cls, edit):
            if edit.rel == "notes/d.md" and edit.after is None:
                _write_note_raw(root, cls, "notes/c.md", b"independent third text")
                raise OSError("disk error")
            return real_apply(root, cls, edit)

        monkeypatch.setattr(journal, "_apply_edit", injected)

        # Call the existing real journal.commit in the existing pytest.raises
        with pytest.raises(OSError):
            journal.commit(
                vault,
                cls,
                edits,
                actor="owner",
                kind="edit",
                now=now,
            )

        # The removal target (d.md) stays
        d_path = vault / layout.CLASS_DIRS[cls] / "notes/d.md"
        assert d_path.exists()

        # The concurrent text survives on c.md
        c_path = vault / layout.CLASS_DIRS[cls] / "notes/c.md"
        assert c_path.read_bytes() == b"independent third text"

        # The created note (a.md) is rolled back - should not exist
        a_path = vault / layout.CLASS_DIRS[cls] / "notes/a.md"
        assert not a_path.exists()

        # Exactly one JSON record remains at state started
        files = [f for f in folder.iterdir() if not f.name.startswith(".")]
        assert len(files) == 1

        with open(files[0]) as f:
            obj = json.loads(f.read())
        assert obj["state"] == "started"

        # Load and verify its edits via journal.load
        loaded = journal.load(vault, files[0].stem)
        assert loaded.id == files[0].stem
        assert files[0].name == f"{loaded.id}.json"
        assert loaded.state == "started"
        assert len(loaded.edits) == 4
        assert loaded.edits[0].rel == "notes/a.md"
        assert loaded.edits[0].before is None
        assert loaded.edits[0].after == "new a"
        assert loaded.edits[1].rel == "notes/b.md"
        assert loaded.edits[1].before == "original b"
        assert loaded.edits[1].after == "updated b"
        assert loaded.edits[2].rel == "notes/c.md"
        assert loaded.edits[2].before == "original c"
        assert loaded.edits[2].after == "updated c"
        assert loaded.edits[3].rel == "notes/d.md"
        assert loaded.edits[3].before == "original d"
        assert loaded.edits[3].after is None

        # No hidden staging files remain
        hidden = [f for f in folder.iterdir() if f.name.startswith(".")]
        assert len(hidden) == 0

        # b.md should have been rolled back to original b
        b_path = vault / layout.CLASS_DIRS[cls] / "notes/b.md"
        assert b_path.read_bytes() == b"original b"
