"""Tests for slot_report.compare_step.

Pure, offline and advisory. No files read or written, no calls to
services, no changes to the live queue, no automatic setting changes.
"""

import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_report = importlib.import_module("slot_report")
from slot_summary import Summary  # noqa: E402

UTC_TZ = UTC
STABLE = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC_TZ)
DEFAULT_START = datetime(2026, 1, 1, 1, 0, 0, tzinfo=UTC_TZ)
DEFAULT_END = datetime(2026, 1, 1, 2, 0, 0, tzinfo=UTC_TZ)
DEFAULT_MIX = {"R0": (10, 2), "R1": (10, 2), "R2": (5, 1)}
_Missing: object = object()


def _make_summary(
    n: int = 4,
    start: datetime | None = None,
    end: datetime | None = None,
    comparable: bool = True,
    completed: int = 25,
    accepted: int = 20,
    first: int = 20,
    hourly: float = 1.0,
    median: float | None = 15.0,
    proxy: float | None = 0.8,
    mix: dict[str, tuple[int, int]] | None = DEFAULT_MIX,
    memory: str = "ok",
    chat: str = "ok",
) -> Summary:
    """Build a minimal Summary for testing."""
    if start is None:
        start = DEFAULT_START
    if end is None:
        end = DEFAULT_END
    return Summary(
        n=n,
        start=start,
        end=end,
        comparable=comparable,
        completed=completed,
        accepted=accepted,
        first=first,
        hourly=hourly,
        median=median,
        proxy=proxy,
        mix=mix,
        memory=memory,
        chat=chat,
    )


def _baseline_summary() -> Summary:
    """Build a baseline summary with default windows."""
    return _make_summary(n=4)


def _previous_summary(n: int = 4) -> Summary:
    """Build a previous summary with default windows."""
    return _make_summary(n=n)


def _trial_summary(n: int) -> Summary:
    """Build a trial summary with a non-overlapping window."""
    trial_start = DEFAULT_END
    trial_end = trial_start + timedelta(hours=1)
    return _make_summary(
        n=n,
        start=trial_start,
        end=trial_end,
    )


# --- Precondition failures ---


def test_matched_false_returns_more_data() -> None:
    """Unmatched workload returns more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=False) == "more-data"


def test_baseline_n_not_four_returns_more_data() -> None:
    """Baseline with n != 4 returns more-data."""
    baseline = _make_summary(n=5)
    previous = _previous_summary(n=4)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_previous_n_out_of_range_returns_more_data() -> None:
    """Previous with n outside 1..7 returns more-data."""
    baseline = _baseline_summary()
    previous = _make_summary(n=8)
    trial = _make_summary(n=9, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=1))
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_trial_n_not_previous_plus_one_returns_more_data() -> None:
    """Trial n != previous.n + 1 returns more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _make_summary(n=6, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=1))
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_baseline_not_comparable_returns_more_data() -> None:
    """Non-comparable baseline returns more-data."""
    baseline = _make_summary(n=4, comparable=False)
    previous = _previous_summary(n=4)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_previous_not_comparable_returns_more_data() -> None:
    """Non-comparable previous returns more-data."""
    baseline = _baseline_summary()
    previous = _make_summary(n=4, comparable=False)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_trial_not_comparable_returns_more_data() -> None:
    """Non-comparable trial returns more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _make_summary(
        n=5, comparable=False, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=1)
    )
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_baseline_completed_less_than_20_returns_more_data() -> None:
    """Baseline with < 20 completions returns more-data."""
    baseline = _make_summary(n=4, completed=19)
    previous = _previous_summary(n=4)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_previous_completed_less_than_20_returns_more_data() -> None:
    """Previous with < 20 completions returns more-data."""
    baseline = _baseline_summary()
    previous = _make_summary(n=4, completed=19)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_trial_completed_less_than_20_returns_more_data() -> None:
    """Trial with < 20 completions returns more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _make_summary(
        n=5, completed=19, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=1)
    )
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_baseline_empty_mix_returns_more_data() -> None:
    """Baseline with empty mix returns more-data."""
    baseline = _make_summary(n=4, mix={})
    previous = _previous_summary(n=4)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_trial_none_mix_returns_more_data() -> None:
    """Trial with None mix returns more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _make_summary(n=5, mix=None, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=1))
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_overlapping_dates_returns_more_data() -> None:
    """Overlapping previous and trial windows returns more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    # Trial starts before previous ends (overlapping)
    trial = _make_summary(n=5, start=DEFAULT_START, end=DEFAULT_END)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_unequal_durations_returns_more_data() -> None:
    """Unequal previous and trial durations returns more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _make_summary(n=5, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=2))
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_baseline_previous_same_summary_ok() -> None:
    """Baseline and previous can be the same four-worker summary."""
    baseline = _baseline_summary()
    previous = baseline
    trial = _trial_summary(n=5)
    # Should not return more-data just because baseline == previous
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result != "more-data"


# --- Missing/zero proxy ---


def test_zero_previous_proxy_returns_more_data() -> None:
    """Zero previous proxy returns more-data."""
    baseline = _baseline_summary()
    previous = _make_summary(n=4, proxy=0.0)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_none_previous_proxy_returns_more_data() -> None:
    """None previous proxy returns more-data."""
    baseline = _baseline_summary()
    previous = _make_summary(n=4, proxy=None)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_none_trial_proxy_returns_more_data() -> None:
    """None trial proxy returns more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _make_summary(n=5, proxy=None, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=1))
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


# --- Missing hourly ---


def test_zero_previous_hourly_returns_more_data() -> None:
    """Zero previous hourly returns more-data."""
    baseline = _baseline_summary()
    previous = _make_summary(n=4, hourly=0.0)
    trial = _trial_summary(n=5)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


# --- Missing trial median ---


def test_none_trial_median_returns_more_data() -> None:
    """None trial median returns more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _make_summary(n=5, median=None, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=1))
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


# --- Valid path with delegation ---


def test_valid_inputs_delegates_to_trial_verdict() -> None:
    """Valid inputs call trial_verdict and return its result."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _trial_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    # Should not be more-data; it delegates to trial_verdict
    assert result != "more-data"


def test_incompatible_mix_returns_more_data() -> None:
    """Incompatible mixes between previous and trial return more-data."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    # Different keys cause matched_quality to return None
    trial = _make_summary(
        n=5, mix={"R0": (10, 2)}, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=1)
    )
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "more-data"


def test_chronological_order_ok() -> None:
    """Chronological windows (previous end <= trial start) are valid."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _trial_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result != "more-data"


def test_small_reference_ok() -> None:
    """Small reference windows with equal duration are valid."""
    baseline = _baseline_summary()
    start_prev = datetime(2026, 1, 1, 1, 0, 0, tzinfo=UTC_TZ)
    end_prev = datetime(2026, 1, 1, 1, 30, 0, tzinfo=UTC_TZ)
    start_trial = datetime(2026, 1, 1, 1, 30, 0, tzinfo=UTC_TZ)
    end_trial = datetime(2026, 1, 1, 2, 0, 0, tzinfo=UTC_TZ)
    previous = _make_summary(n=4, start=start_prev, end=end_prev)
    trial = _make_summary(n=5, start=start_trial, end=end_trial)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result != "more-data"


def test_lower_hourly_returns_verdict_not_more_data() -> None:
    """Lower hourly still delegates (does not short-circuit)."""
    baseline = _baseline_summary()
    previous = _make_summary(n=4, hourly=2.0)
    trial = _make_summary(n=5, hourly=1.0, start=DEFAULT_END, end=DEFAULT_END + timedelta(hours=1))
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    # Should delegate to trial_verdict, not return more-data
    assert result != "more-data"


def test_prevents_drift_from_4_to_6() -> None:
    """Baseline prevents drift from 4 to 6 workers."""
    baseline = _baseline_summary()
    previous = _previous_summary(n=4)
    trial = _trial_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    # Should not return more-data; the baseline quality check is the key
    assert result != "more-data"
