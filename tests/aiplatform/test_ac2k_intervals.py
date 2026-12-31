"""Tests for work_rates timing validation and stream_rates edge cases."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_metrics = importlib.import_module("slot_metrics")


def _make_row(
    job: str = "code",
    lane: str = "local",
    result: str = "review",
    attempt: int | str = 1,
) -> dict[str, object]:
    """Return a minimal row mapping for work_rates."""
    return {"job": job, "lane": lane, "result": result, "attempt": attempt}


def test_overflow_wall_seconds() -> None:
    """wall_seconds 10**400 raises ValueError for unrepresentable time."""
    with pytest.raises(ValueError):
        slot_metrics.work_rates([_make_row()], 10**400)


def test_zero_division_wall_seconds() -> None:
    """wall_seconds 5e-324 raises ValueError for nonfinite rate."""
    rows = [_make_row()]
    with pytest.raises(ValueError):
        slot_metrics.work_rates(rows, 5e-324)


def test_infinity_rate_wall_seconds() -> None:
    """wall_seconds 1e-308 with accepts raises ValueError for nonfinite rate."""
    rows = [_make_row()]
    with pytest.raises(ValueError):
        slot_metrics.work_rates(rows, 1e-308)


def test_normal_1_5_second_window() -> None:
    """Two accepted in 1.5 seconds gives 4800 per hour."""
    rows = [
        _make_row(result="review", attempt=1),
        _make_row(result="review", attempt=2),
    ]
    completed, accepted, first_attempts, accepted_per_hour, first_pass_fraction = (
        slot_metrics.work_rates(rows, 1.5)
    )
    assert completed == 2
    assert accepted == 2
    assert first_attempts == 1
    assert accepted_per_hour == 4800.0
    assert first_pass_fraction == 1.0


def test_zero_accepts_tiny_duration() -> None:
    """Zero accepts at tiny positive time gives zero rate."""
    completed, accepted, first_attempts, accepted_per_hour, first_pass_fraction = (
        slot_metrics.work_rates([_make_row(result="failed", attempt=2)], 5e-324)
    )
    assert completed == 1
    assert accepted == 0
    assert first_attempts == 0
    assert accepted_per_hour == 0.0
    assert first_pass_fraction is None


def test_stream_rates_one_shot_generator() -> None:
    """A single-use generator with two attempts works correctly."""

    def gen():
        yield {
            "job": "code",
            "lane": "local",
            "result": "review",
            "tokens_out": 50,
            "decode_ms": 500,
        }
        yield {
            "job": "code",
            "lane": "local",
            "result": "failed",
            "tokens_out": 100,
            "decode_ms": 1000,
        }

    completed, measured, median_tps = slot_metrics.stream_rates(gen())
    assert completed == 2
    assert measured == 2
    assert median_tps == 100.0


def test_tokens_out_1_decode_ms_1() -> None:
    """tokens_out=1 and decode_ms=1 gives 1000 tps."""
    rows = [{"job": "code", "lane": "local", "result": "review", "tokens_out": 1, "decode_ms": 1}]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 1
    assert measured == 1
    assert median_tps == 1000.0


def test_max_i64_timing_values() -> None:
    """Both timing values 2**63-1 are allowed."""
    max_i64 = 2**63 - 1
    rows = [
        {
            "job": "code",
            "lane": "local",
            "result": "review",
            "tokens_out": max_i64,
            "decode_ms": max_i64,
        }
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 1
    assert measured == 1
    assert median_tps == 1000.0


def test_decode_ms_exceeds_max_i64() -> None:
    """decode_ms=2**63 is invalid and skipped."""
    rows = [
        {
            "job": "code",
            "lane": "local",
            "result": "review",
            "tokens_out": 10,
            "decode_ms": 2**63,
        }
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 1
    assert measured == 0
    assert median_tps is None
