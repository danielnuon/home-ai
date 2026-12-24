"""Tests that usage_for_run never raises, even with oversized shim lines."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
job_usage = importlib.import_module("job_usage")


def _write_bytes(path: Path, data: bytes) -> None:
    """Write raw *data* to *path*."""
    path.write_bytes(data)


def test_oversized_prompt_returns_empty_result(tmp_path: Path) -> None:
    """A log with one valid shim line then one with 5,000-digit prompt returns empty result."""
    log = tmp_path / "log.txt"
    valid_line = (
        "shim: call abc123 prompt 100 cached 50 prefill 10 in 5 ms, "
        "think 200 answer 300 in 10 ms, streams 1, stop <EOS>\n"
    )
    # Build a prompt with 5,000 digits (exceeds int() limit)
    huge_prompt = "9" * 5000
    bad_line = (
        f"shim: call xyz789 prompt {huge_prompt} cached 50 prefill 10 in 5 ms, "
        "think 200 answer 300 in 10 ms, streams 1, stop <EOS>\n"
    )
    data = (valid_line + bad_line).encode("utf-8")
    _write_bytes(log, data)
    result = job_usage.usage_for_run(log)
    assert result == {
        "calls": 0,
        "tokens_in": None,
        "cached_tokens": None,
        "tokens_out": None,
        "prefill_ms": None,
        "decode_ms": None,
        "max_streams": None,
    }


def test_valid_lines_match_local_usage(tmp_path: Path) -> None:
    """A log with only valid lines gives the same totals as local_usage."""
    log = tmp_path / "log.txt"
    valid_line = (
        "shim: call abc123 prompt 100 cached 50 prefill 10 in 5 ms, "
        "think 200 answer 300 in 10 ms, streams 1, stop <EOS>\n"
    )
    _write_bytes(log, valid_line.encode("utf-8"))
    result = job_usage.usage_for_run(log)
    expected = job_usage.local_usage([valid_line])
    assert result == expected


def test_missing_path_returns_empty_result(tmp_path: Path) -> None:
    """A missing path gives the empty result."""
    log = tmp_path / "nonexistent.txt"
    result = job_usage.usage_for_run(log)
    assert result == {
        "calls": 0,
        "tokens_in": None,
        "cached_tokens": None,
        "tokens_out": None,
        "prefill_ms": None,
        "decode_ms": None,
        "max_streams": None,
    }
