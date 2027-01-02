"""Regression tests for matched confirmation and comparable flag identity checks.

Pure, offline and advisory. No files read or written, no calls to
services, no changes to the live queue, no automatic setting changes.
"""

import dataclasses
import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_report = importlib.import_module("slot_report")
from slot_summary import Summary  # noqa: E402

UTC_TZ = UTC
BASE = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC_TZ)
DEFAULT_MIX: dict[str, tuple[int, int]] = {"R1": (30, 27)}


def _make_summary(
    n: int = 4,
    start: datetime | None = None,
    end: datetime | None = None,
    comparable: Any = True,
    completed: Any = 30,
    accepted: int = 28,
    first: int = 27,
    hourly: float | None = None,
    median: float | None = 30.0,
    proxy: float | None = None,
    mix: dict[str, tuple[int, int]] | None = DEFAULT_MIX,
    memory: str = "ok",
    chat: str = "ok",
) -> Summary:
    """Build a minimal Summary for testing."""
    if start is None:
        start = datetime(2026, 1, 1, 1 + (n - 4), 0, 0, tzinfo=UTC_TZ)
    if end is None:
        end = datetime(2026, 1, 1, 2 + (n - 4), 0, 0, tzinfo=UTC_TZ)
    if proxy is None:
        proxy = 125.0 if n == 5 else 100.0
    if hourly is None:
        hourly = 35.0 if n == 5 else 28.0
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


def test_matched_int_one_returns_more_data() -> None:
    """matched=1 (truthy int) should not pass prereqs and returns more-data."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4)
    trial = _make_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched=1)
    assert result == "more-data"


def test_matched_string_false_returns_more_data() -> None:
    """matched="false" (truthy string) should not pass prereqs and returns more-data."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4)
    trial = _make_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched="false")
    assert result == "more-data"


def test_matched_list_true_returns_more_data() -> None:
    """matched=[True] (truthy list) should not pass prereqs and returns more-data."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4)
    trial = _make_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched=[True])
    assert result == "more-data"


def test_baseline_comparable_string_false_returns_more_data() -> None:
    """baseline.comparable="false" should not pass and returns more-data."""
    baseline = _make_summary(n=4, comparable="false")
    previous = _make_summary(n=4)
    trial = _make_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_previous_comparable_string_false_returns_more_data() -> None:
    """previous.comparable="false" should not pass and returns more-data."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4, comparable="false")
    trial = _make_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_trial_comparable_string_false_returns_more_data() -> None:
    """trial.comparable="false" should not pass and returns more-data."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4)
    trial = _make_summary(n=5, comparable="false")
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_completed_float_returns_more_data() -> None:
    """completed=20.5 (float) should not pass and returns more-data."""
    baseline = _make_summary(n=4, completed=20.5)
    previous = _make_summary(n=4)
    trial = _make_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_advise_matched_false_returns_evidence() -> None:
    """advise with matched="false" returns (5,"evidence") instead of (6,"trial")."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4)
    trial = _make_summary(n=5)
    now = datetime(2026, 1, 1, 3, 0, 0, tzinfo=UTC_TZ)
    result = slot_report.advise(
        baseline=baseline,
        previous=previous,
        trial=trial,
        now=now,
        matched="false",
        ceiling=8,
        pin=None,
        ready=50,
        elapsed=86400,
        locked=False,
    )
    assert result == (5, "evidence")


def test_positive_control_compare_step_pass() -> None:
    """Positive control with valid data and matched=True returns pass."""
    start = datetime(2026, 1, 1, 1, 0, 0, tzinfo=UTC_TZ)
    end = datetime(2026, 1, 1, 2, 0, 0, tzinfo=UTC_TZ)
    baseline = slot_report.Summary(
        n=4,
        start=start,
        end=end,
        comparable=True,
        completed=30,
        accepted=28,
        first=27,
        hourly=28.0,
        median=30.0,
        proxy=100.0,
        mix={"R1": (30, 27)},
        memory="ok",
        chat="ok",
    )
    previous = baseline
    trial = dataclasses.replace(
        previous,
        n=5,
        start=end,
        end=end + timedelta(hours=1),
        proxy=125.0,
        hourly=35.0,
    )
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "pass"


def test_positive_control_advise_and_compare() -> None:
    """Positive control using _make_summary(n=4) twice and _make_summary(n=5)."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4)
    trial = _make_summary(n=5)
    result_compare = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result_compare == "pass"
    result_advise = slot_report.advise(
        baseline=baseline,
        previous=previous,
        trial=trial,
        now=trial.end,
        matched=True,
        ceiling=8,
        pin=None,
        ready=50,
        elapsed=86400,
        locked=False,
    )
    assert result_advise == (6, "trial")
