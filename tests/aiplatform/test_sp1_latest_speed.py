"""Tests for latest_speed in job_usage."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
job_usage = importlib.import_module("job_usage")


def _make_line(
    think: int = 200,
    answer: int = 300,
    decode_ms: int = 1000,
) -> str:
    """Build one shim call line."""
    return (
        f"shim: call abc123 prompt 100 cached 50 "
        f"prefill 10 in 5 ms, "
        f"think {think} answer {answer} in {decode_ms} ms, "
        f"streams 1, stop <EOS>\n"
    )


def _write_bytes(path: Path, data: bytes) -> None:
    """Write raw *data* to *path*."""
    path.write_bytes(data)


def test_one_call_speed(tmp_path: Path) -> None:
    """30 thinking and 10 answer tokens in 1000 ms gives 40.0."""
    log = tmp_path / "log.txt"
    _write_bytes(log, _make_line(think=30, answer=10, decode_ms=1000).encode())
    assert job_usage.latest_speed(log) == 40.0


def test_two_calls_uses_last(tmp_path: Path) -> None:
    """Two calls: only the last one counts."""
    log = tmp_path / "log.txt"
    lines = _make_line(think=10, answer=10, decode_ms=1000) + _make_line(
        think=30, answer=10, decode_ms=1000
    )
    _write_bytes(log, lines.encode())
    assert job_usage.latest_speed(log) == 40.0


def test_unrelated_lines_after_last_call(tmp_path: Path) -> None:
    """Unrelated lines after the last call line are skipped."""
    log = tmp_path / "log.txt"
    lines = _make_line(think=30, answer=10, decode_ms=1000) + "some unrelated line\n"
    _write_bytes(log, lines.encode())
    assert job_usage.latest_speed(log) == 40.0


def test_newest_call_zero_decode_ms(tmp_path: Path) -> None:
    """Newest call with 0 ms: None even though an older call was fine."""
    log = tmp_path / "log.txt"
    lines = _make_line(think=30, answer=10, decode_ms=1000) + _make_line(
        think=30, answer=10, decode_ms=0
    )
    _write_bytes(log, lines.encode())
    assert job_usage.latest_speed(log) is None


def test_newest_call_zero_tokens(tmp_path: Path) -> None:
    """Newest call with 0 tokens: None even though an older call was fine."""
    log = tmp_path / "log.txt"
    lines = _make_line(think=30, answer=10, decode_ms=1000) + _make_line(
        think=0, answer=0, decode_ms=1000
    )
    _write_bytes(log, lines.encode())
    assert job_usage.latest_speed(log) is None


def test_missing_file(tmp_path: Path) -> None:
    """Missing file: None."""
    log = tmp_path / "nonexistent.txt"
    assert job_usage.latest_speed(log) is None


def test_empty_file(tmp_path: Path) -> None:
    """Empty file: None."""
    log = tmp_path / "log.txt"
    _write_bytes(log, b"")
    assert job_usage.latest_speed(log) is None


def test_folder_instead_of_file(tmp_path: Path) -> None:
    """A folder instead of a file: None."""
    log = tmp_path / "adir"
    log.mkdir()
    assert job_usage.latest_speed(log) is None


def test_huge_number_in_line(tmp_path: Path) -> None:
    """A line with a 5,000-digit number: None, no exception."""
    log = tmp_path / "log.txt"
    huge_prompt = "9" * 5000
    bad_line = (
        f"shim: call xyz789 prompt {huge_prompt} cached 50 "
        f"prefill 10 in 5 ms, think 200 answer 300 in 10 ms, "
        f"streams 1, stop <EOS>\n"
    )
    _write_bytes(log, bad_line.encode())
    assert job_usage.latest_speed(log) is None


def test_file_longer_than_65536_last_line_good(tmp_path: Path) -> None:
    """A file longer than 65,536 bytes whose last line is a good call: its speed."""
    log = tmp_path / "log.txt"
    # Build a file > 65536 bytes with a good call at the end
    padding = "x" * 65_600
    good_line = _make_line(think=30, answer=10, decode_ms=1000)
    data = (padding + "\n" + good_line).encode()
    _write_bytes(log, data)
    assert job_usage.latest_speed(log) == 40.0


def test_only_call_before_last_65536(tmp_path: Path) -> None:
    """A file whose only call line sits before the last 65,536 bytes: None."""
    log = tmp_path / "log.txt"
    # Put a good call, then fill the rest with non-call lines
    good_line = _make_line(think=30, answer=10, decode_ms=1000)
    padding = "z" * 70_000
    data = (good_line + padding).encode()
    _write_bytes(log, data)
    assert job_usage.latest_speed(log) is None


def test_65600_padding_one_line_good(tmp_path: Path) -> None:
    """65,600 padding characters and a good call on one single line: None."""
    log = tmp_path / "log.txt"
    padding = "x" * 65_600
    good_line = _make_line(think=30, answer=10, decode_ms=1000)
    data = (padding + good_line).encode()
    _write_bytes(log, data)
    assert job_usage.latest_speed(log) is None


def test_exactly_65536_first_line_only_call(tmp_path: Path) -> None:
    """A file of exactly 65,536 bytes whose first line is its only call line: that call's speed."""
    log = tmp_path / "log.txt"
    good_line = _make_line(think=30, answer=10, decode_ms=1000)
    # good_line is 100 bytes (with newline), pad to exactly 65536
    padding = "x" * (65_536 - len(good_line.encode()))
    data = (padding + good_line).encode()
    _write_bytes(log, data)
    assert job_usage.latest_speed(log) == 40.0


def test_1000_tokens_1000_ms(tmp_path: Path) -> None:
    """1000 tokens in 1000 ms: 1000.0."""
    log = tmp_path / "log.txt"
    _write_bytes(log, _make_line(think=500, answer=500, decode_ms=1000).encode())
    assert job_usage.latest_speed(log) == 1000.0


def test_1001_tokens_1000_ms(tmp_path: Path) -> None:
    """1001 tokens in 1000 ms: None."""
    log = tmp_path / "log.txt"
    _write_bytes(log, _make_line(think=500, answer=501, decode_ms=1000).encode())
    assert job_usage.latest_speed(log) is None
