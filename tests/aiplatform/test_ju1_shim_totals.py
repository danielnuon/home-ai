"""Tests for local_usage shim totals aggregation."""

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


def test_one_formatted_line():
    """A single valid shim line returns correct totals."""
    lines = [_shim_line("r1", 100, 20, 30, 40)]
    result = job_usage.local_usage(lines)
    assert result == {
        "calls": 1,
        "tokens_in": 100,
        "cached_tokens": 20,
        "tokens_out": 70,
        "prefill_ms": 10,
        "decode_ms": 20,
        "max_streams": 1,
    }


def test_two_calls_including_cached_and_reasoning():
    """Two calls accumulate prompt, cached, think and answer."""
    lines = [
        _shim_line("r1", 100, 20, 30, 40),
        _shim_line("r2", 200, 50, 60, 80),
    ]
    result = job_usage.local_usage(lines)
    assert result == {
        "calls": 2,
        "tokens_in": 300,
        "cached_tokens": 70,
        "tokens_out": 210,
        "prefill_ms": 20,
        "decode_ms": 40,
        "max_streams": 1,
    }


def test_no_matching_lines():
    """No valid shim lines returns calls zero and None token values."""
    lines = ["some random text", "another unrelated line"]
    result = job_usage.local_usage(lines)
    assert result == {
        "calls": 0,
        "tokens_in": None,
        "cached_tokens": None,
        "tokens_out": None,
        "prefill_ms": None,
        "decode_ms": None,
        "max_streams": None,
    }


def test_malformed_input():
    """Malformed lines are skipped without error."""
    lines = ["not a shim line", "shim: bad", ""]
    result = job_usage.local_usage(lines)
    assert result == {
        "calls": 0,
        "tokens_in": None,
        "cached_tokens": None,
        "tokens_out": None,
        "prefill_ms": None,
        "decode_ms": None,
        "max_streams": None,
    }


def test_thousands_of_digits_followed_by_valid_line():
    """Excessive digits raise ValueError; valid line after is not reached."""
    huge = "9" * 10000
    prefix = "shim: call r1 prompt "
    suffix = " cached 0 prefill 0 in 0 ms, think 0 answer 0 in 0 ms, streams 0, stop eos"
    lines = [prefix + huge + suffix]
    with pytest.raises(ValueError):
        job_usage.local_usage(lines)


def test_zero_token_records():
    """Records with zero tokens are counted and summed correctly."""
    lines = [_shim_line("r1", 0, 0, 0, 0)]
    result = job_usage.local_usage(lines)
    assert result == {
        "calls": 1,
        "tokens_in": 0,
        "cached_tokens": 0,
        "tokens_out": 0,
        "prefill_ms": 10,
        "decode_ms": 20,
        "max_streams": 1,
    }


def test_generator_input():
    """A generator of lines works the same as a list."""

    def gen():
        yield _shim_line("r1", 10, 5, 15, 20)
        yield _shim_line("r2", 30, 25, 35, 45)

    result = job_usage.local_usage(gen())
    assert result == {
        "calls": 2,
        "tokens_in": 40,
        "cached_tokens": 30,
        "tokens_out": 115,
        "prefill_ms": 20,
        "decode_ms": 40,
        "max_streams": 1,
    }


def test_no_private_marker_in_output():
    """Output dict must not contain private markers or extra keys."""
    lines = [_shim_line("r1", 100, 20, 30, 40)]
    result = job_usage.local_usage(lines)
    allowed_keys = {
        "calls",
        "tokens_in",
        "cached_tokens",
        "tokens_out",
        "prefill_ms",
        "decode_ms",
        "max_streams",
    }
    assert set(result.keys()) == allowed_keys
    for key in result:
        assert not key.startswith("_"), f"Private key found: {key}"
