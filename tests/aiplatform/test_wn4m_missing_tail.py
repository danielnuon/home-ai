"""Weekly numbers: _tail edge cases (wn4m)."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import weekly_numbers  # noqa: E402

_SMALL_MAX = 64


def _write_file(path: Path, data: bytes) -> None:
    """Write bytes to a file."""
    path.write_bytes(data)


def _patched_tail(path: Path) -> bytes:
    """Call _tail with MAX_BYTES patched to _SMALL_MAX."""
    with patch.object(weekly_numbers, "MAX_BYTES", _SMALL_MAX):
        return weekly_numbers._tail(path)


def _patched_tail_rows(path: Path) -> list:
    """Call tail_rows with MAX_BYTES patched to _SMALL_MAX."""
    with patch.object(weekly_numbers, "MAX_BYTES", _SMALL_MAX):
        return weekly_numbers.tail_rows(path)


class TestTailEmptyAndSmall:
    """_tail with empty and small files."""

    def test_empty_file(self, tmp_path: Path) -> None:
        """Empty file returns b"".

        C1: Empty list-shaped input.
        """
        path = tmp_path / "empty.jsonl"
        _write_file(path, b"")
        assert _patched_tail(path) == b""

    def test_small_file_no_cut(self, tmp_path: Path) -> None:
        """File smaller than MAX_BYTES returns full content."""
        path = tmp_path / "small.jsonl"
        _write_file(path, b'{"a": 1}\n{"b": 2}\n')
        assert _patched_tail(path) == b'{"a": 1}\n{"b": 2}\n'


class TestTailExactlyMaxBytes:
    """_tail with file exactly MAX_BYTES."""

    def test_exact_max_bytes_no_trailing_newline(self, tmp_path: Path) -> None:
        """A complete valid exactly MAX_BYTES file without trailing newline still counts."""
        path = tmp_path / "exact.jsonl"
        data = b"x" * _SMALL_MAX
        _write_file(path, data)
        assert _patched_tail(path) == data

    def test_exact_max_bytes_with_trailing_newline(self, tmp_path: Path) -> None:
        """A complete valid exactly MAX_BYTES file with trailing newline counts."""
        path = tmp_path / "exact_nl.jsonl"
        data = b"x" * (_SMALL_MAX - 1) + b"\n"
        _write_file(path, data)
        assert _patched_tail(path) == data


class TestTailCutNoNewline:
    """_tail when content was cut with no newline in the tail."""

    def test_cut_no_newline_returns_empty(self, tmp_path: Path) -> None:
        """When cut and no newline found, return b"".

        C5: A bad entry among good ones is skipped without using up a slot.
        """
        data = b"a" * 100
        path = tmp_path / "no_nl.jsonl"
        _write_file(path, data)
        assert _patched_tail(path) == b""

    def test_junk_before_parseable_no_newline(self, tmp_path: Path) -> None:
        """One byte of junk before an otherwise parseable object and no newline."""
        # File > 64 bytes: 60 junk + 1 junk byte + 7 bytes JSON, no newline
        prefix = b"p" * 60
        junk = b"\x00"
        json_part = b'{"x":1}'
        data = prefix + junk + json_part  # 68 bytes
        path = tmp_path / "junk.jsonl"
        _write_file(path, data)
        # Last 64 bytes start at byte 4, contains no newline
        assert _patched_tail(path) == b""


class TestTailCutWithNewline:
    """_tail when content was cut with newline in the tail."""

    def test_cut_with_newline_returns_after_first_nl(self, tmp_path: Path) -> None:
        """When cut, return bytes after first newline only."""
        line = b"line1\n"
        data = line * 20  # 80 bytes
        path = tmp_path / "cut_nl.jsonl"
        _write_file(path, data)
        result = _patched_tail(path)
        # Last 64 bytes start at byte 16
        # bytes[16:80] = 16 * "line1\n" = 80 bytes, but we only get 64
        # bytes[16:80] truncated to 64 = bytes[16:16+64] = bytes[16:80] = 64 bytes
        # That's 16 "line1\n" = 80 bytes... no, 64 bytes = 64/6 = 10.67 lines
        # 10 full lines = 60 bytes + 4 bytes of next line = "line"
        # Wait: bytes[16:80] is 64 bytes. That's lines 3-13 (11 lines) minus 2 bytes
        # Actually: 64 bytes / 6 bytes per line = 10 full + 4 remaining
        # 10 * 6 = 60, so 60 bytes of "line1\n" * 10, then "line"
        # first \n at position 5 (0-indexed within the 64-byte slice)
        # Return data[6:] = remaining 58 bytes
        expected = data[-64:].split(b"\n", 1)[1]
        assert result == expected

    def test_cut_line_followed_by_complete_line(self, tmp_path: Path) -> None:
        """One cut line followed by a complete line."""
        line = b"0123456789" * 3 + b"\n"  # 31 bytes
        data = line * 5  # 155 bytes
        path = tmp_path / "cut_complete.jsonl"
        _write_file(path, data)
        result = _patched_tail(path)
        # Last 64 bytes start at byte 91
        # bytes[91:155] = 64 bytes
        expected = data[-64:].split(b"\n", 1)[1]
        assert result == expected


class TestTailOSError:
    """_tail returns b"" on OSError for fstat and read."""

    def test_fstat_oserror(self, tmp_path: Path) -> None:
        """fstat OSError returns b"".

        C5: A bad entry among good ones is skipped.
        """
        path = tmp_path / "bad.jsonl"
        _write_file(path, b'{"a":1}\n')

        def failing_fstat(fd):
            raise OSError("fstat failed")

        with patch("os.fstat", failing_fstat):
            result = _patched_tail(path)
        assert result == b""

    def test_read_oserror(self, tmp_path: Path) -> None:
        """read OSError returns b"".

        C5: A bad entry among good ones is skipped.
        """
        path = tmp_path / "bad_read.jsonl"
        _write_file(path, b"x" * 100)

        def failing_read(fd, size):
            raise OSError("read failed")

        with patch("os.read", failing_read):
            result = _patched_tail(path)
        assert result == b""


class TestTailSymlinkAndNonRegular:
    """_tail rejects symlinks and non-regular files."""

    def test_symlink_rejected(self, tmp_path: Path) -> None:
        """Symlink is rejected via O_NOFOLLOW, returns b"".

        C3: Idempotence - symlinks are consistently rejected.
        """
        real_file = tmp_path / "real.jsonl"
        _write_file(real_file, b'{"a":1}\n')
        link = tmp_path / "link.jsonl"
        link.symlink_to(real_file)
        assert _patched_tail(link) == b""

    def test_non_regular_file_rejected(self, tmp_path: Path) -> None:
        """Non-regular file (directory) is rejected, returns b"".

        C3: Idempotence - non-regular files are consistently rejected.
        """
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        assert _patched_tail(subdir) == b""


class TestTailNoLeakedDescriptors:
    """_tail closes exactly once on every open-success path."""

    def test_close_called_exactly_once_normal(self, tmp_path: Path) -> None:
        """Normal path: close called exactly once."""
        close_calls = []

        _orig_close = os.close

        def recording_close(fd):
            close_calls.append(fd)
            return _orig_close(fd)

        path = tmp_path / "normal.jsonl"
        _write_file(path, b'{"a":1}\n{"b":2}\n')
        with patch("os.close", recording_close):
            _patched_tail(path)
        assert len(close_calls) == 1

    def test_close_called_exactly_once_fstat_error(self, tmp_path: Path) -> None:
        """fstat error path: close called exactly once."""
        close_calls = []

        _orig_close = os.close

        def recording_close(fd):
            close_calls.append(fd)
            return _orig_close(fd)

        def failing_fstat(fd):
            raise OSError("fstat failed")

        path = tmp_path / "fstat_err.jsonl"
        _write_file(path, b'{"a":1}\n')
        with patch("os.fstat", failing_fstat), patch("os.close", recording_close):
            _patched_tail(path)
        assert len(close_calls) == 1

    def test_close_called_exactly_once_read_error(self, tmp_path: Path) -> None:
        """read error path: close called exactly once."""
        close_calls = []

        _orig_close = os.close

        def recording_close(fd):
            close_calls.append(fd)
            return _orig_close(fd)

        def failing_read(fd, size):
            raise OSError("read failed")

        path = tmp_path / "read_err.jsonl"
        _write_file(path, b"x" * 100)
        with patch("os.read", failing_read), patch("os.close", recording_close):
            _patched_tail(path)
        assert len(close_calls) == 1

    def test_read_failure_one_close(self, tmp_path: Path) -> None:
        """Read failure path: close called exactly once."""
        close_count = [0]

        _orig_close = os.close

        def failing_close(fd):
            close_count[0] += 1
            if close_count[0] == 1:
                return _orig_close(fd)
            raise AssertionError("second close")

        def failing_read(fd, size):
            raise OSError("read failed")

        path = tmp_path / "close_err.jsonl"
        _write_file(path, b"x" * 100)
        with patch("os.read", failing_read), patch("os.close", failing_close):
            _patched_tail(path)
        assert close_count[0] == 1

    def test_close_called_exactly_once_non_regular(self, tmp_path: Path) -> None:
        """Non-regular file path: close called exactly once."""
        close_calls = []

        _orig_close = os.close

        def recording_close(fd):
            close_calls.append(fd)
            return _orig_close(fd)

        subdir = tmp_path / "subdir"
        subdir.mkdir()
        with patch("os.close", recording_close):
            _patched_tail(subdir)
        assert len(close_calls) == 1

    def test_close_raises_OSError_then_AssertionError(self, tmp_path: Path) -> None:
        """First close really closes the fd then raises OSError; second raises AssertionError.

        C2: Close once - the second close must not happen.
        """
        close_count = [0]

        _orig_close = os.close

        def failing_close(fd):
            close_count[0] += 1
            if close_count[0] == 1:
                _orig_close(fd)
                raise OSError("close failed")
            raise AssertionError("second close")

        path = tmp_path / "close_err.jsonl"
        _write_file(path, b"x" * 100)
        with patch("os.close", failing_close):
            result = _patched_tail(path)
        assert result == b""
        assert close_count[0] == 1


class TestTailRowsIntegration:
    """tail_rows integration tests with patched MAX_BYTES."""

    def test_tail_rows_with_valid_data(self, tmp_path: Path) -> None:
        """tail_rows returns parsed objects from valid JSON lines."""
        path = tmp_path / "valid.jsonl"
        _write_file(path, b'{"a": 1}\n{"b": 2}\n{"c": 3}\n')
        assert _patched_tail_rows(path) == [{"a": 1}, {"b": 2}, {"c": 3}]

    def test_tail_rows_with_cut_data(self, tmp_path: Path) -> None:
        """tail_rows skips incomplete first line after cut."""
        path = tmp_path / "cut.jsonl"
        lines = [b'{"a": 1}\n', b'{"b": 2}\n', b'{"c": 3}\n']
        data = b"".join(lines) * 5  # 135 bytes
        _write_file(path, data)
        result = _patched_tail_rows(path)
        # Last 64 bytes with cut, first line dropped
        assert isinstance(result, list)
        assert result == [
            {"c": 3},
            {"a": 1},
            {"b": 2},
            {"c": 3},
            {"a": 1},
            {"b": 2},
            {"c": 3},
        ]

    def test_tail_rows_empty(self, tmp_path: Path) -> None:
        """tail_rows returns empty list for empty file."""
        path = tmp_path / "empty.jsonl"
        _write_file(path, b"")
        assert _patched_tail_rows(path) == []


class TestTailO_NONBlockPreserved:
    """_tail preserves O_NONBLOCK flag."""

    def test_o_nonblock_preserved(self, tmp_path: Path) -> None:
        """O_NONBLOCK is passed to os.open and not stripped."""
        path = tmp_path / "nonblock.jsonl"
        _write_file(path, b'{"a":1}\n')

        open_called_with = []

        _orig_open = os.open

        def recording_open(path_arg, flags, *args, **kwargs):
            open_called_with.append(flags)
            return _orig_open(path_arg, flags, *args, **kwargs)

        with patch("os.open", recording_open):
            _patched_tail(path)
        assert len(open_called_with) == 1
        assert open_called_with[0] & os.O_NONBLOCK == os.O_NONBLOCK
