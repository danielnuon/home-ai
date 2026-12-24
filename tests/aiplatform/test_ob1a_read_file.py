"""Tests for _read_text in scripts/local-coder/outbox.py."""

import os
import stat
import sys
import types
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import outbox  # noqa: E402


def test_hello(tmp_path: Path) -> None:
    r"""héllo\n comes back unchanged."""
    p = tmp_path / "test.txt"
    p.write_bytes("héllo\n".encode())
    assert outbox._read_text(p) == "héllo\n"


def test_exact_max_bytes(tmp_path: Path) -> None:
    """Exactly MAX_BYTES bytes come back unchanged."""
    p = tmp_path / "test.txt"
    p.write_bytes(b"x" * outbox.MAX_BYTES)
    assert outbox._read_text(p) == "x" * outbox.MAX_BYTES


def test_max_bytes_plus_one(tmp_path: Path) -> None:
    """MAX_BYTES + 1 bytes raises ValueError."""
    p = tmp_path / "test.txt"
    p.write_bytes(b"x" * (outbox.MAX_BYTES + 1))
    with pytest.raises(ValueError, match="too large"):
        outbox._read_text(p)


def test_hardlink(tmp_path: Path) -> None:
    """A hard-linked file raises ValueError."""
    p = tmp_path / "test.txt"
    p.write_bytes(b"hello")
    os.link(p, tmp_path / "test2.txt")
    with pytest.raises(ValueError, match="has a second name"):
        outbox._read_text(p)


def test_folder(tmp_path: Path) -> None:
    """A folder raises ValueError."""
    d = tmp_path / "subdir"
    d.mkdir()
    with pytest.raises(ValueError, match="not a regular file"):
        outbox._read_text(d)


def test_fifo(tmp_path: Path) -> None:
    """A FIFO raises ValueError and doesn't hang."""
    fifo = tmp_path / "myfifo"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="not a regular file"):
        outbox._read_text(fifo)


def test_fstat_too_large(tmp_path: Path) -> None:
    """os.fstat patched to report st_size 1 for a file of MAX_BYTES + 1 bytes: too large."""
    p = tmp_path / "test.txt"
    p.write_bytes(b"x" * (outbox.MAX_BYTES + 1))

    original_fstat = os.fstat

    def patched_fstat(fd):
        return types.SimpleNamespace(
            st_mode=stat.S_IFREG | 0o644,
            st_nlink=1,
            st_size=1,
        )

    try:
        os.fstat = patched_fstat
        with pytest.raises(ValueError, match="too large"):
            outbox._read_text(p)
    finally:
        os.fstat = original_fstat


def test_read_chunked(tmp_path: Path) -> None:
    """os.read patched to return at most 3 bytes per call: the whole text comes back."""
    text = "hello world"
    p = tmp_path / "test.txt"
    p.write_bytes(text.encode("utf-8"))

    original_read = os.read

    def patched_read(fd, maxbytes):
        return original_read(fd, min(maxbytes, 3))

    try:
        os.read = patched_read
        assert outbox._read_text(p) == text
    finally:
        os.read = original_read


def test_symlink(tmp_path: Path) -> None:
    """A symbolic link raises OSError."""
    target = tmp_path / "target.txt"
    target.write_bytes(b"hello")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    with pytest.raises(OSError):
        outbox._read_text(link)


def test_missing_file(tmp_path: Path) -> None:
    """A missing file raises OSError."""
    p = tmp_path / "nonexistent.txt"
    with pytest.raises(OSError):
        outbox._read_text(p)


def test_invalid_utf8(tmp_path: Path) -> None:
    """Invalid bytes: plain ValueError with text "not UTF-8" and suppress_context True."""
    p = tmp_path / "test.txt"
    p.write_bytes(b"\xff")
    with pytest.raises(ValueError, match="not UTF-8") as exc_info:
        outbox._read_text(p)
    assert type(exc_info.value) is ValueError
    assert exc_info.value.__suppress_context__ is True


def test_close_called_on_failure(tmp_path: Path) -> None:
    """os.close is called once when a check fails."""
    p = tmp_path / "test.txt"
    p.write_bytes(b"hello")

    close_count = [0]
    original_close = os.close

    def patched_close(fd):
        close_count[0] += 1
        return original_close(fd)

    try:
        os.close = patched_close
        # Use a folder to trigger "not a regular file"
        d = tmp_path / "subdir"
        d.mkdir()
        with pytest.raises(ValueError, match="not a regular file"):
            outbox._read_text(d)
        assert close_count[0] == 1
    finally:
        os.close = original_close
