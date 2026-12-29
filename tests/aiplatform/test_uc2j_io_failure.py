"""Tests for partial write failure handling in the change journal."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault import changes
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


@pytest.mark.parametrize(
    "case,before,after,rel",
    [
        ("new_note", None, "next new content", "notes/new-note.md"),
        ("replace", "old content", "next new content", "notes/new-note.md"),
    ],
)
def test_partial_write_cleans_up(
    tmp_path: Path,
    case: str,
    before: str | None,
    after: str,
    rel: str,
) -> None:
    """Clean up a partially written new note and any temporary replacement on error."""
    vault = _build_vault(tmp_path)
    cls = DataClass.PUBLIC
    now = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)
    edit = changes.Edit(rel=rel, before=before, after=after)

    if before is not None:
        _write_note_raw(vault, cls, rel, before.encode())

    original_write_all = changes._write_all
    call_count = 0

    def mock_write_all(fd: int, data: bytes) -> None:
        nonlocal call_count
        if data == after.encode() and call_count == 0:
            os.write(fd, data[:2])
            call_count += 1
            raise OSError("partial write")
        original_write_all(fd, data)

    changes._write_all = mock_write_all
    try:
        with pytest.raises(OSError, match="partial write"):
            changes.commit(
                vault,
                cls,
                (edit,),
                actor="owner",
                kind="edit",
                now=now,
            )
    finally:
        changes._write_all = original_write_all

    assert call_count == 1

    class_dir = vault / layout.CLASS_DIRS[cls]
    note_path = class_dir / rel

    if before is None:
        assert not note_path.exists(), f"new note should not exist: {case}"
    else:
        assert note_path.is_file(), f"note should exist as file: {case}"
        assert note_path.read_bytes() == before.encode(), "old bytes should be unchanged"

    assert not any(p.name.startswith(".") for p in note_path.parent.iterdir()), (
        "no dot files should remain in note directory"
    )

    system_dir = vault / layout.SYSTEM
    changes_dir = system_dir / changes.FOLDER
    if changes_dir.exists():
        for f in changes_dir.iterdir():
            assert not f.name.startswith("."), f"dot temp file found: {f.name}"

    records = list(changes_dir.glob("*.json")) if changes_dir.exists() else []
    assert len(records) == 0, "no journal record should exist"
