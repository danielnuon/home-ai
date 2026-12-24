"""Tests for usage_for_run in job_usage."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
job_usage = importlib.import_module("job_usage")


def _write_bytes(path: Path, data: bytes) -> None:
    """Write raw *data* to *path*."""
    path.write_bytes(data)


def test_single_call_log_with_noisy_bytes(tmp_path: Path) -> None:
    """Verify exact totals via a fake one-call log with noisy bytes."""
    log = tmp_path / "log.txt"
    shim_line = (
        "shim: call abc123 prompt 100 cached 50 prefill 10 in 5 ms, "
        "think 200 answer 300 in 10 ms, streams 1, stop <EOS>\n"
    )
    data = b"\xff\xfe\x00\x01" + shim_line.encode("utf-8") + b"\x00\x00\x00"
    _write_bytes(log, data)
    result = job_usage.usage_for_run(log)
    assert result == {
        "calls": 1,
        "tokens_in": 100,
        "cached_tokens": 50,
        "tokens_out": 500,
        "prefill_ms": 5,
        "decode_ms": 10,
        "max_streams": 1,
    }


def test_missing_log(tmp_path: Path) -> None:
    """Return local_usage(()) for a missing log."""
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


def test_directory_path(tmp_path: Path) -> None:
    """Return local_usage(()) when the path is a directory."""
    result = job_usage.usage_for_run(tmp_path)
    assert result == {
        "calls": 0,
        "tokens_in": None,
        "cached_tokens": None,
        "tokens_out": None,
        "prefill_ms": None,
        "decode_ms": None,
        "max_streams": None,
    }


def test_boundary_exactly_4_million_bytes(tmp_path: Path) -> None:
    """Boundary exactly 4 million bytes should be accepted."""
    log = tmp_path / "log.txt"
    shim_line = (
        "shim: call x prompt 10 cached 5 prefill 1 in 1 ms, "
        "think 2 answer 3 in 1 ms, streams 1, stop <EOS>\n"
    )
    shim_bytes = shim_line.encode("utf-8")
    padding = b"a" * (4_000_000 - len(shim_bytes))
    _write_bytes(log, padding + shim_bytes)
    result = job_usage.usage_for_run(log)
    assert result == {
        "calls": 1,
        "tokens_in": 10,
        "cached_tokens": 5,
        "tokens_out": 5,
        "prefill_ms": 1,
        "decode_ms": 1,
        "max_streams": 1,
    }


def test_boundary_limit_plus_one(tmp_path: Path) -> None:
    """Limit plus one (4_000_001 bytes) returns local_usage(())."""
    log = tmp_path / "log.txt"
    shim_line = (
        "shim: call x prompt 10 cached 5 prefill 1 in 1 ms, "
        "think 2 answer 3 in 1 ms, streams 1, stop <EOS>\n"
    )
    shim_bytes = shim_line.encode("utf-8")
    padding = b"a" * (4_000_001 - len(shim_bytes))
    _write_bytes(log, padding + shim_bytes)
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


def test_no_input_paths_in_results(tmp_path: Path) -> None:
    """No input paths in results."""
    log = tmp_path / "log.txt"
    shim_line = (
        "shim: call x prompt 10 cached 5 prefill 1 in 1 ms, "
        "think 2 answer 3 in 1 ms, streams 1, stop <EOS>\n"
    )
    _write_bytes(log, shim_line.encode("utf-8"))
    result = job_usage.usage_for_run(log)
    for value in result.values():
        assert "log" not in str(value).lower() or value is None
