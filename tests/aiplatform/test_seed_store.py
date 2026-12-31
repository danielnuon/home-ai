"""Tests for adding a line to the known-bug results file."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import seed_store


def test_lines_are_added_to_a_private_file(tmp_path: Path) -> None:
    """The first call makes the file with mode 600; the second adds to it."""
    path = tmp_path / "r.jsonl"
    seed_store.append_line(path, "é\n")
    seed_store.append_line(path, "b\n")
    assert path.read_text(encoding="utf-8") == "é\nb\n"
    assert path.stat().st_mode & 0o777 == 0o600


def test_a_cut_line_is_closed_first(tmp_path: Path) -> None:
    """Half a line from a crash does not swallow the next one."""
    path = tmp_path / "r.jsonl"
    path.write_text('a\n{"ha')
    seed_store.append_line(path, "b\n")
    assert path.read_text() == 'a\n{"ha\nb\n'


@pytest.mark.parametrize("fails", ["zero", "error"])
def test_a_failed_write_leaves_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fails: str
) -> None:
    """After three bytes the write stops; the file is as it was."""
    path = tmp_path / "r.jsonl"
    path.write_text("a\n")
    real, calls = os.write, []

    def write(fd: int, data: bytes) -> int:
        calls.append(len(data))
        if len(calls) == 1:
            return real(fd, data[:3])
        if fails == "error" or len(calls) > 2:
            raise OSError("made-up fault")
        return 0

    monkeypatch.setattr(os, "write", write)
    with pytest.raises(OSError):
        seed_store.append_line(path, "bcdefg\n")
    assert calls == [7, 4]
    assert path.read_text() == "a\n"


@pytest.mark.parametrize("kind", ["folder", "link", "second name", "pipe"])
def test_only_a_plain_file_of_its_own(tmp_path: Path, kind: str) -> None:
    """Anything else is refused at once, and what it points at stays as it was."""
    path, other = tmp_path / "r.jsonl", tmp_path / "other"
    other.write_text("kept\n")
    if kind == "folder":
        path.mkdir()
    elif kind == "link":
        path.symlink_to(other)
    elif kind == "second name":
        os.link(other, path)
    else:
        os.mkfifo(path)
    match = "plain file" if kind in ("second name", "pipe") else None
    with pytest.raises(OSError, match=match):
        seed_store.append_line(path, "b\n")
    assert other.read_text() == "kept\n"
