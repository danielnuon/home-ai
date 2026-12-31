"""Tests for aggregate_rate in slot_metrics."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import importlib

slot_metrics = importlib.import_module("slot_metrics")


def _make_row(
    job: str = "code",
    lane: str = "local",
    result: str = "review",
    tokens_out: int = 10,
    decode_ms: int = 100,
    max_streams: int = 1,
    attempt: int = 1,
) -> dict[str, object]:
    """Return a minimal row mapping for aggregate_rate."""
    return {
        "job": job,
        "lane": lane,
        "result": result,
        "tokens_out": tokens_out,
        "decode_ms": decode_ms,
        "max_streams": max_streams,
        "attempt": attempt,
    }


def test_main_scenario_unequal_attempts() -> None:
    """Two attempts of unequal durations, failed included, n=4 gives 160.

    (30 tokens, 1000ms, 4 streams) and (90 tokens, 2000ms, 2 streams).
    """
    rows = [
        _make_row(tokens_out=30, decode_ms=1000, max_streams=4),
        _make_row(tokens_out=90, decode_ms=2000, max_streams=2, result="failed"),
    ]
    result = slot_metrics.aggregate_rate(rows, 4)
    assert result == 160.0


def test_missing_max_streams() -> None:
    """Missing max_streams among completed rows returns None."""
    row = _make_row()
    del row["max_streams"]
    result = slot_metrics.aggregate_rate([row], 1)
    assert result is None


def test_over_saturation() -> None:
    """max_streams exceeding n returns None."""
    row = _make_row(max_streams=5)
    result = slot_metrics.aggregate_rate([row], 4)
    assert result is None


def test_under_saturation() -> None:
    """No attempt reached n streams, returns None."""
    rows = [
        _make_row(tokens_out=30, decode_ms=1000, max_streams=3),
        _make_row(tokens_out=90, decode_ms=2000, max_streams=2),
    ]
    result = slot_metrics.aggregate_rate(rows, 4)
    assert result is None


def test_bool_tokens_out() -> None:
    """Bool tokens_out is rejected, returns None."""
    row = _make_row(tokens_out=True)
    result = slot_metrics.aggregate_rate([row], 1)
    assert result is None


def test_bool_decode_ms() -> None:
    """Bool decode_ms is rejected, returns None."""
    row = _make_row(decode_ms=True)
    result = slot_metrics.aggregate_rate([row], 1)
    assert result is None


def test_bad_timing_among_valid() -> None:
    """A bad timing among valid rows returns None."""
    rows = [
        _make_row(tokens_out=10, decode_ms=100, max_streams=1),
        _make_row(tokens_out="bad", decode_ms=100, max_streams=1),
    ]
    result = slot_metrics.aggregate_rate(rows, 1)
    assert result is None


def test_infra_ignored() -> None:
    """Infra jobs are skipped like in stream_rates."""
    rows = [
        {
            "job": "infra",
            "lane": "local",
            "result": "review",
            "tokens_out": 10,
            "decode_ms": 100,
            "max_streams": 1,
        },
        _make_row(tokens_out=10, decode_ms=100, max_streams=1),
    ]
    result = slot_metrics.aggregate_rate(rows, 1)
    assert result == 100.0


def test_reviewer_ignored() -> None:
    """Reviewer result is skipped like in stream_rates."""
    rows = [
        _make_row(result="reviewer", tokens_out=10, decode_ms=100, max_streams=1),
        _make_row(tokens_out=10, decode_ms=100, max_streams=1),
    ]
    result = slot_metrics.aggregate_rate(rows, 1)
    assert result == 100.0


def test_n_outside_range() -> None:
    """n outside 1..8 raises ValueError."""
    with pytest.raises(ValueError, match="must be a plain int"):
        slot_metrics.aggregate_rate([], 0)
    with pytest.raises(ValueError, match="must be a plain int"):
        slot_metrics.aggregate_rate([], 9)
    with pytest.raises(ValueError, match="must be a plain int"):
        slot_metrics.aggregate_rate([], True)


def test_outputs_zero() -> None:
    """Zero tokens_out is valid (non-negative), should compute."""
    rows = [
        _make_row(tokens_out=0, decode_ms=100, max_streams=1),
    ]
    result = slot_metrics.aggregate_rate(rows, 1)
    assert result == 0.0


def test_empty_rows() -> None:
    """Empty input returns None."""
    result = slot_metrics.aggregate_rate([], 1)
    assert result is None


def test_generator_input() -> None:
    """A generator with two attempts of unequal durations works."""

    def gen():
        yield _make_row(tokens_out=30, decode_ms=1000, max_streams=4)
        yield _make_row(tokens_out=90, decode_ms=2000, max_streams=2, result="failed")

    result = slot_metrics.aggregate_rate(gen(), 4)
    assert result == 160.0
