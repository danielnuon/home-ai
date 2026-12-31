"""Tests for work_rates in slot_metrics."""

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
    attempt: int | str = 1,
) -> dict[str, object]:
    """Return a minimal row mapping for work_rates."""
    return {"job": job, "lane": lane, "result": result, "attempt": attempt}


def test_main_scenario() -> None:
    """First failure then retry, two first wins, one second-attempt failure, infra in 1800 s.

    Expected: 5 completed, 3 accepted, 3 firsts, 6 per hour, 2/3 pass.
    """
    rows = [
        _make_row(result="failed", attempt=1),
        _make_row(result="review", attempt=2),
        _make_row(result="review", attempt=1),
        _make_row(result="review", attempt=1),
        _make_row(result="failed", attempt=2),
        # infra lane should be ignored
        {"job": "infra", "lane": "local", "result": "review", "attempt": 1},
    ]
    completed, accepted, first_attempts, accepted_per_hour, first_pass_fraction = (
        slot_metrics.work_rates(rows, 1800.0)
    )
    assert completed == 5
    assert accepted == 3
    assert first_attempts == 3
    assert accepted_per_hour == 6.0
    assert first_pass_fraction == 2 / 3


def test_empty_rows() -> None:
    """Empty input yields all zeros and None fraction."""
    completed, accepted, first_attempts, _, first_pass_fraction = slot_metrics.work_rates([], 100.0)
    assert completed == 0
    assert accepted == 0
    assert first_attempts == 0
    assert first_pass_fraction is None


def test_single_use_iterator() -> None:
    """A single-use iterator is consumed correctly."""

    def gen():
        yield _make_row(result="review", attempt=1)

    completed, accepted, first_attempts, accepted_per_hour, first_pass_fraction = (
        slot_metrics.work_rates(gen(), 3600.0)
    )
    assert completed == 1
    assert accepted == 1
    assert first_attempts == 1
    assert accepted_per_hour == 1.0
    assert first_pass_fraction == 1.0


def test_invalid_wall_seconds_bool() -> None:
    """Bool wall_seconds raises ValueError."""
    with pytest.raises(ValueError):
        slot_metrics.work_rates([], True)


def test_invalid_wall_seconds_negative() -> None:
    """Nonpositive wall_seconds raises ValueError."""
    with pytest.raises(ValueError):
        slot_metrics.work_rates([], -1.0)


def test_invalid_wall_seconds_zero() -> None:
    """Zero wall_seconds raises ValueError."""
    with pytest.raises(ValueError):
        slot_metrics.work_rates([], 0.0)


def test_invalid_wall_seconds_string() -> None:
    """Non-numeric wall_seconds raises ValueError."""
    with pytest.raises(ValueError):
        slot_metrics.work_rates([], "abc")


def test_invalid_wall_seconds_nan() -> None:
    """Nonfinite (nan) wall_seconds raises ValueError."""
    with pytest.raises(ValueError):
        slot_metrics.work_rates([], float("nan"))


def test_invalid_wall_seconds_inf() -> None:
    """Nonfinite (inf) wall_seconds raises ValueError."""
    with pytest.raises(ValueError):
        slot_metrics.work_rates([], float("inf"))


def test_bool_attempt_ignored() -> None:
    """Bool attempt values are not treated as first attempts."""
    rows = [
        _make_row(result="review", attempt=True),
    ]
    completed, accepted, first_attempts, _, first_pass_fraction = slot_metrics.work_rates(
        rows, 3600.0
    )
    assert completed == 1
    assert accepted == 1
    assert first_attempts == 0
    assert first_pass_fraction is None


def test_wrong_lanes_ignored() -> None:
    """Jobs in lanes other than 'local' are skipped."""
    rows = [
        _make_row(lane="remote", result="review", attempt=1),
        _make_row(lane="local", result="review", attempt=1),
    ]
    completed, accepted, first_attempts, _, first_pass_fraction = slot_metrics.work_rates(
        rows, 3600.0
    )
    assert completed == 1
    assert accepted == 1
    assert first_attempts == 1
    assert first_pass_fraction == 1.0


def test_no_first_attempts() -> None:
    """No first attempts yields None fraction."""
    rows = [
        _make_row(result="review", attempt=2),
        _make_row(result="failed", attempt=3),
    ]
    completed, accepted, first_attempts, _, first_pass_fraction = slot_metrics.work_rates(
        rows, 3600.0
    )
    assert completed == 2
    assert accepted == 1
    assert first_attempts == 0
    assert first_pass_fraction is None


def test_non_mapping_row_ignored() -> None:
    """Non-mapping rows are skipped without error."""
    rows = [
        "not a mapping",
        42,
        _make_row(result="review", attempt=1),
    ]
    completed, accepted, first_attempts, accepted_per_hour, first_pass_fraction = (
        slot_metrics.work_rates(rows, 3600.0)
    )
    assert completed == 1
    assert accepted == 1
    assert first_attempts == 1
    assert accepted_per_hour == 1.0
    assert first_pass_fraction == 1.0


def test_wrong_job_ignored() -> None:
    """Jobs other than 'code' are skipped."""
    rows = [
        _make_row(job="review_job", result="review", attempt=1),
        _make_row(job="code", result="review", attempt=1),
    ]
    completed, accepted, first_attempts, _, first_pass_fraction = slot_metrics.work_rates(
        rows, 3600.0
    )
    assert completed == 1
    assert accepted == 1
    assert first_attempts == 1
    assert first_pass_fraction == 1.0
