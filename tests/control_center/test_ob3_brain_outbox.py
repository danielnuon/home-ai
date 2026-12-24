"""Tests for Outbox.request – brain's outbox to the local queue (ob3)."""

import os
from pathlib import Path

import pytest

from control_center.backends.errors import ConflictError, RefusedError
from control_center.backends.outbox import Outbox


def _make_outbox(tmp_path: Path) -> Outbox:
    """Create an Outbox backed by a temporary folder."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    return Outbox(folder=folder)


# ── Basic write ──────────────────────────────────────────────────────────


def test_request_writes_file(tmp_path: Path) -> None:
    """Request writes <item>.request.md with exact UTF-8 bytes, mode 0o644.

    Returns the display path, and leaves no other file.
    """
    ob = _make_outbox(tmp_path)
    result = ob.request("idea-1", "hello world")

    assert result == "queue/work/idea-1/request.md"

    expected_file = tmp_path / "outbox" / "idea-1.request.md"
    assert expected_file.exists()
    assert expected_file.read_bytes() == b"hello world"

    mode = expected_file.stat().st_mode & 0o777
    assert mode == 0o644

    # No other files in the outbox
    files = list((tmp_path / "outbox").iterdir())
    assert len(list(files)) == 1


def test_request_under_strict_umask(tmp_path: Path) -> None:
    """File gets mode 0o644 even under umask 0o077."""
    ob = _make_outbox(tmp_path)
    old_umask = os.umask(0o077)
    try:
        ob.request("idea-2", "data")
    finally:
        os.umask(old_umask)

    expected_file = tmp_path / "outbox" / "idea-2.request.md"
    mode = expected_file.stat().st_mode & 0o777
    assert mode == 0o644


# ── Size limits ──────────────────────────────────────────────────────────


def test_request_16000_chars_passes(tmp_path: Path) -> None:
    """16,000 characters pass."""
    ob = _make_outbox(tmp_path)
    text = "x" * 16_000
    result = ob.request("idea-3", text)
    assert result == "queue/work/idea-3/request.md"
    expected_file = tmp_path / "outbox" / "idea-3.request.md"
    assert expected_file.read_bytes() == text.encode("utf-8")


def test_request_16001_chars_refused(tmp_path: Path) -> None:
    """16,001 characters are refused."""
    ob = _make_outbox(tmp_path)
    text = "x" * 16_001
    with pytest.raises(RefusedError, match="too long"):
        ob.request("idea-4", text)
    assert not (tmp_path / "outbox" / "idea-4.request.md").exists()


def test_request_blank_text_refused(tmp_path: Path) -> None:
    """Blank text is refused."""
    ob = _make_outbox(tmp_path)
    with pytest.raises(RefusedError, match="blank"):
        ob.request("idea-5", "")
    assert not (tmp_path / "outbox" / "idea-5.request.md").exists()


def test_request_nul_refused(tmp_path: Path) -> None:
    """A NUL character is refused."""
    ob = _make_outbox(tmp_path)
    with pytest.raises(RefusedError, match="NUL"):
        ob.request("idea-6", "hello\x00world")
    assert not (tmp_path / "outbox" / "idea-6.request.md").exists()


# ── Invalid item ids ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "item",
    [
        "",
        "../x",
        "Idea-a",
        "-a",
        "idea-a\n",
        "a" * 41,
    ],
)
def test_invalid_items_refused(tmp_path: Path, item: str) -> None:
    r"""Items "", "../x", "Idea-a", "-a", "idea-a\n" and 41 letters are refused.

    Nothing is written, and the message doesn't hold the value.
    """
    ob = _make_outbox(tmp_path)
    with pytest.raises(RefusedError):
        ob.request(item, "some text")
    # Nothing written
    files = list((tmp_path / "outbox").iterdir())
    assert len(list(files)) == 0


def test_invalid_item_message_does_not_hold_value(tmp_path: Path) -> None:
    """The error message doesn't contain the invalid item value."""
    ob = _make_outbox(tmp_path)
    with pytest.raises(RefusedError) as exc_info:
        ob.request("Idea-a", "text")
    assert "Idea-a" not in str(exc_info.value)


# ── Valid item ids ───────────────────────────────────────────────────────


def test_idea_with_date_accepted(tmp_path: Path) -> None:
    """'idea-20260102-030405-a1b2c3' is accepted."""
    ob = _make_outbox(tmp_path)
    result = ob.request("idea-20260102-030405-a1b2c3", "content")
    assert result == "queue/work/idea-20260102-030405-a1b2c3/request.md"
    expected_file = tmp_path / "outbox" / "idea-20260102-030405-a1b2c3.request.md"
    assert expected_file.exists()
    # One link (st_nlink == 1)
    assert expected_file.stat().st_nlink == 1


def test_finding_with_hex_accepted(tmp_path: Path) -> None:
    """'finding-0123456789abcdef' is accepted, and the file has one link."""
    ob = _make_outbox(tmp_path)
    result = ob.request("finding-0123456789abcdef", "content")
    assert result == "queue/work/finding-0123456789abcdef/request.md"
    expected_file = tmp_path / "outbox" / "finding-0123456789abcdef.request.md"
    assert expected_file.exists()
    assert expected_file.stat().st_nlink == 1


# ── Duplicate item ───────────────────────────────────────────────────────


def test_duplicate_item_raises_conflict(tmp_path: Path) -> None:
    """The same item twice raises ConflictError with 'already waiting'.

    The first file keeps its bytes.
    """
    ob = _make_outbox(tmp_path)
    ob.request("idea-10", "first content")
    with pytest.raises(ConflictError, match="already waiting"):
        ob.request("idea-10", "second content")
    expected_file = tmp_path / "outbox" / "idea-10.request.md"
    assert expected_file.read_bytes() == b"first content"


# ── Missing folder ───────────────────────────────────────────────────────


def test_missing_folder_raises_conflict(tmp_path: Path) -> None:
    """A missing folder raises ConflictError."""
    folder = tmp_path / "nonexistent"
    ob = Outbox(folder=folder)
    with pytest.raises(ConflictError, match="couldn't reach"):
        ob.request("idea-11", "text")


def test_missing_folder_no_tmp_file(tmp_path: Path) -> None:
    """No .tmp- file is left when folder is missing."""
    folder = tmp_path / "nonexistent"
    ob = Outbox(folder=folder)
    with pytest.raises(ConflictError):
        ob.request("idea-12", "text")
    # No files at all
    assert not list(folder.iterdir()) if folder.exists() else True


# ── os.fsync OSError ─────────────────────────────────────────────────────


def test_fsync_oserror_raises_conflict(tmp_path: Path) -> None:
    """os.fsync raising OSError raises ConflictError, and no .tmp- file is left."""
    ob = _make_outbox(tmp_path)

    def failing_fsync(fd: int) -> None:
        raise OSError("simulated fsync failure")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(os, "fsync", failing_fsync)
        with pytest.raises(ConflictError, match="couldn't reach"):
            ob.request("idea-13", "text")

    # No .tmp- file left
    tmp_files = [f for f in (tmp_path / "outbox").iterdir() if f.name.startswith(".tmp-")]
    assert len(tmp_files) == 0


# ── Symlink at final name ────────────────────────────────────────────────


def test_symlink_at_final_name_not_followed(tmp_path: Path) -> None:
    """A symbolic link already at the final name is not followed or replaced."""
    ob = _make_outbox(tmp_path)
    final_path = tmp_path / "outbox" / "idea-14.request.md"
    # Create a symlink at the final name
    final_path.symlink_to("/tmp/some_target")

    with pytest.raises(ConflictError, match="already waiting"):
        ob.request("idea-14", "text")

    # The symlink still exists, unchanged
    assert final_path.is_symlink()
