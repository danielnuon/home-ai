"""Tests for decode_ms, prefill_ms, and max_streams in local_usage."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

job_usage = importlib.import_module("job_usage")


def _shim_line(  # noqa: PLR0913
    run: str,
    prompt: int,
    cached: int,
    think: int,
    answer: int,
    *,
    prefill_ms: int = 10,
    decode_ms: int = 20,
    streams: int = 1,
) -> str:
    """Build a synthetic shim call line."""
    return (
        f"shim: call {run} prompt {prompt} cached {cached} "
        f"prefill 100 in {prefill_ms} ms, think {think} answer {answer} "
        f"in {decode_ms} ms, streams {streams}, stop eos"
    )


def test_two_calls_decode_and_prefill_summed():
    """Two calls: decode_ms 400+600=1000, prefill_ms 50+70=120, max_streams max(2,4)=4."""
    lines = [
        _shim_line("r1", 100, 20, 30, 40, prefill_ms=50, decode_ms=400, streams=2),
        _shim_line("r2", 200, 50, 60, 80, prefill_ms=70, decode_ms=600, streams=4),
    ]
    result = job_usage.local_usage(lines)
    assert result["decode_ms"] == 1000
    assert result["prefill_ms"] == 120
    assert result["max_streams"] == 4


def test_one_call_max_streams():
    """One call with streams 1 -> max_streams 1."""
    lines = [_shim_line("r1", 100, 20, 30, 40, streams=1)]
    result = job_usage.local_usage(lines)
    assert result["max_streams"] == 1


def test_unrelated_lines_all_none():
    """Unrelated lines only -> all three None."""
    lines = ["some random text", "another unrelated line"]
    result = job_usage.local_usage(lines)
    assert result["prefill_ms"] is None
    assert result["decode_ms"] is None
    assert result["max_streams"] is None


def test_oversized_decode_ms_raises_valueerror():
    """A line with 5000 digits in decode_ms raises ValueError from local_usage."""
    huge = "9" * 5000
    line = (
        f"shim: call r1 prompt 100 cached 50 prefill 10 in 5 ms, "
        f"think 200 answer 300 in {huge} ms, streams 1, stop eos"
    )
    with pytest.raises(ValueError):
        job_usage.local_usage([line])


def test_oversized_decode_ms_usage_for_run_returns_all_none(tmp_path: Path) -> None:
    """usage_for_run on a file with that line returns the all-None result without raising."""
    log = tmp_path / "log.txt"
    huge = "9" * 5000
    line = (
        f"shim: call r1 prompt 100 cached 50 prefill 10 in 5 ms, "
        f"think 200 answer 300 in {huge} ms, streams 1, stop eos\n"
    )
    log.write_text(line)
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
