"""Tests for outbox.read_checked (spec ob1-read-checked)."""

import json
import os
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import outbox  # noqa: E402


def _write_file(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def _write_bytes(path: Path, content: bytes) -> None:
    path.write_bytes(content)


class TestRequestMd:
    """Tests for kind == 'request.md'."""

    def test_spaces_and_linebreaks_unchanged(self, tmp_path: Path) -> None:
        """A request with spaces and line breaks around it comes back unchanged."""
        text = "  \n\t  hello world  \n\t  "
        fpath = tmp_path / "item1.request.md"
        _write_file(fpath, text)
        assert outbox.read_checked(fpath, "request.md") == text

    def test_exactly_16000_four_byte_chars(self, tmp_path: Path) -> None:
        """A request of exactly 16,000 four-byte chars comes back unchanged."""
        text = "\U0001f600" * 16000  # 4 bytes each in UTF-8
        fpath = tmp_path / "item1.request.md"
        _write_file(fpath, text)
        assert outbox.read_checked(fpath, "request.md") == text

    def test_16001_chars_raises(self, tmp_path: Path) -> None:
        """16,001 characters raises ValueError."""
        text = "a" * 16001
        fpath = tmp_path / "item1.request.md"
        _write_file(fpath, text)
        with pytest.raises(ValueError, match="too long"):
            outbox.read_checked(fpath, "request.md")

    def test_blank_raises(self, tmp_path: Path) -> None:
        """A text that is only whitespace raises ValueError."""
        fpath = tmp_path / "item1.request.md"
        _write_file(fpath, " \n\t")
        with pytest.raises(ValueError, match="blank"):
            outbox.read_checked(fpath, "request.md")

    def test_nul_raises(self, tmp_path: Path) -> None:
        """A text with a NUL character raises ValueError."""
        fpath = tmp_path / "item1.request.md"
        _write_bytes(fpath, b"hello\x00world")
        with pytest.raises(ValueError, match="holds a NUL"):
            outbox.read_checked(fpath, "request.md")

    def test_marker_word_not_in_message_when_too_long(self, tmp_path: Path) -> None:
        """A request that holds 'marker-word' and is too long.

        The message doesn't hold 'marker-word'.
        """
        # Build a message that contains "marker-word" but is too long
        marker = "marker-word"
        text = marker + "a" * 16001
        fpath = tmp_path / "item1.request.md"
        _write_file(fpath, text)
        with pytest.raises(ValueError) as exc_info:
            outbox.read_checked(fpath, "request.md")
        assert "marker-word" not in str(exc_info.value)


class TestApprovedJson:
    """Tests for kind == 'approved.json'."""

    def _good_approval(self) -> dict:
        return {"version": 1, "digest": "a" * 64}

    def test_good_approved_json(self, tmp_path: Path) -> None:
        """A good approved.json comes back compact with a newline."""
        data = self._good_approval()
        fpath = tmp_path / "item1.approved.json"
        _write_file(fpath, json.dumps(data))
        result = outbox.read_checked(fpath, "approved.json")
        assert result == json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"

    def test_good_cancelled_json(self, tmp_path: Path) -> None:
        """A good cancelled.json comes back compact with a newline."""
        data = {"version": 1}
        fpath = tmp_path / "item1.cancelled.json"
        _write_file(fpath, json.dumps(data))
        result = outbox.read_checked(fpath, "cancelled.json")
        assert result == json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"

    def test_approval_as_cancelled_raises(self, tmp_path: Path) -> None:
        """An approval sent as 'cancelled.json' raises ValueError."""
        data = self._good_approval()
        fpath = tmp_path / "item1.cancelled.json"
        _write_file(fpath, json.dumps(data))
        with pytest.raises(ValueError, match="wrong fields"):
            outbox.read_checked(fpath, "cancelled.json")

    def test_cancel_as_approved_raises(self, tmp_path: Path) -> None:
        """A cancel sent as 'approved.json' raises ValueError."""
        data = {"version": 1}
        fpath = tmp_path / "item1.approved.json"
        _write_file(fpath, json.dumps(data))
        with pytest.raises(ValueError, match="wrong fields"):
            outbox.read_checked(fpath, "approved.json")


class TestUnknownKind:
    """Tests for unknown kind."""

    def test_unknown_kind_no_file_open(self, tmp_path: Path) -> None:
        """An unknown kind raises ValueError without opening the file."""
        fpath = tmp_path / "item1.nonexistent.md"
        # Don't create the file
        with pytest.raises(ValueError, match="unknown kind"):
            outbox.read_checked(fpath, "nonexistent.md")


class TestSymlinkAndHardlink:
    """Tests for symlinks and hard links."""

    def test_symlink_raises_oserror(self, tmp_path: Path) -> None:
        """A symbolic link raises OSError."""
        target = tmp_path / "target.request.md"
        _write_file(target, "hello")
        link = tmp_path / "link.request.md"
        link.symlink_to(target)
        with pytest.raises(OSError):
            outbox.read_checked(link, "request.md")

    def test_hardlink_raises_valueerror(self, tmp_path: Path) -> None:
        """A hard-linked file raises ValueError."""
        target = tmp_path / "target.request.md"
        _write_file(target, "hello")
        link = tmp_path / "link.request.md"
        os.link(target, link)
        with pytest.raises(ValueError, match="has a second name"):
            outbox.read_checked(link, "request.md")
