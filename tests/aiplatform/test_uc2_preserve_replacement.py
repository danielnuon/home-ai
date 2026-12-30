"""Tests for commit preserving a replacement when _write_all raises OSError."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.tool_server.identity import DataClass
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


@pytest.fixture()
def _patch_write_all(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Save the real _write_all and return a tracking dict."""
    real = journal._write_all
    info: dict = {"reached": False}

    def patched(fd: int, data: bytes) -> None:
        if data == b"abcdef":
            info["reached"] = True
            # Write b"abc" into the fd that was opened for the replacement
            os.write(fd, b"abc")
            # Unlink ONLY notes/a.md while its old fd is still open
            vault = info.get("vault")
            if vault is not None:
                note_path = vault / "internal" / "notes" / "a.md"
                os.unlink(str(note_path))
                # Write b"abc" into a FRESH file under that exact same name
                fresh_fd = os.open(str(note_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                try:
                    os.write(fresh_fd, b"abc")
                    os.fsync(fresh_fd)
                finally:
                    os.close(fresh_fd)
                # Capture the inode of the fresh file
                fresh_stat = os.stat(str(note_path))
                original_stat = os.fstat(fd)
                # Assert stat differs from the original fd
                assert fresh_stat.st_ino != original_stat.st_ino
                info["fresh_inode"] = fresh_stat.st_ino
                info["fresh_bytes"] = b"abc"
            raise OSError("replacement triggered")
        real(fd, data)

    monkeypatch.setattr(journal, "_write_all", patched)
    return info


def test_preserve_replacement_on_oserror(tmp_path: Path, _patch_write_all: dict) -> None:
    """Commit with a replacement edit raises OSError and the replacement stays intact."""
    vault = _build_vault(tmp_path)
    _patch_write_all["vault"] = vault

    # Create the original note at notes/a.md
    note_path = vault / "internal" / "notes" / "a.md"
    note_path.parent.mkdir(parents=True, exist_ok=True)
    original_content = b"original content"
    note_path.write_bytes(original_content)
    original_stat = note_path.stat()
    original_inode = original_stat.st_ino

    now = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)

    with pytest.raises(OSError):
        journal.commit(
            vault,
            DataClass.INTERNAL,
            (journal.Edit("notes/a.md", None, "abcdef"),),
            actor="owner",
            kind="note",
            now=now,
        )

    # Verify the note callback happened exactly once
    assert _patch_write_all["reached"] is True

    # After failure compare inode and bytes with this replacement
    assert note_path.exists()
    final_stat = note_path.stat()
    assert final_stat.st_ino == _patch_write_all["fresh_inode"]
    assert note_path.read_bytes() == _patch_write_all["fresh_bytes"]

    # The replacement must remain intact, not the original
    assert final_stat.st_ino != original_inode
    assert note_path.read_bytes() != original_content
