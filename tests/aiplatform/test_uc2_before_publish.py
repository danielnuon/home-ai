"""Tests for the before-publish write path in the change journal."""

import os
from datetime import UTC
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import ChangeConflictError, Edit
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


def test_write_all_monkeypatch_manual_write_and_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Replace b'known' with b'planned' and verify manual write and ChangeConflictError."""
    from datetime import datetime

    vault = _build_vault(tmp_path)
    cls = DataClass.INTERNAL
    rel = "notes/a.md"
    _write_note_raw(vault, cls, rel, b"known")

    callback_ran = False
    original_write_all = journal._write_all
    class_dir = vault / layout.CLASS_DIRS[cls]
    filepath = class_dir / rel

    def patched_write_all(fd: int, data: bytes) -> None:
        nonlocal callback_ran
        original_write_all(fd, data)
        if data == b"planned":
            with open(filepath, "wb") as f:
                f.write(b"manual")
        callback_ran = True

    monkeypatch.setattr(journal, "_write_all", patched_write_all)

    edits = (Edit(rel=rel, before="known", after="planned"),)

    with pytest.raises(ChangeConflictError):
        journal.commit(
            vault,
            cls,
            edits,
            actor="owner",
            kind="note",
            now=datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC),
        )

    assert callback_ran is True

    assert filepath.read_bytes() == b"manual"

    system = vault / layout.SYSTEM
    records_dir = system / journal.FOLDER
    if not records_dir.exists():
        entries = []
    else:
        entries = [e for e in os.listdir(records_dir) if not e.startswith(".")]
    assert len(entries) == 0
