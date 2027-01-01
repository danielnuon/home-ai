"""Test throughput ratios from worker advice with matched compare_step."""

from __future__ import annotations

import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

_scripts = str(Path(__file__).resolve().parent.parent.parent / "scripts" / "local-coder")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import importlib

slot_report = importlib.import_module("slot_report")

T0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
T1 = T0 + timedelta(hours=1)
T2 = T1 + timedelta(hours=1)
MIX: dict[str, tuple[int, int]] = {"R1": (30, 27)}


def _summary(
    n: int, start: datetime, end: datetime, hourly: float, proxy: float
) -> slot_report.Summary:  # type: ignore[name-defined]
    """Build a comparable Summary with given parameters."""
    return slot_report.Summary(
        n=n,
        start=start,
        end=end,
        comparable=True,
        completed=30,
        accepted=28,
        first=27,
        hourly=hourly,
        median=30.0,
        proxy=proxy,
        mix=MIX,
        memory="ok",
        chat="ok",
    )


def test_hourly_ratio_below_threshold() -> None:
    """hourly=27 vs previous=28 returns 'hourly'."""
    baseline = _summary(4, T0, T1, 28.0, 100.0)
    previous = _summary(1, T1, T2, 28.0, 100.0)
    trial = _summary(2, T2, T2 + timedelta(hours=1), 27.0, 150.0)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "hourly"


def test_equal_hourly_passes() -> None:
    """Equal hourly 28 and 28 with sufficient speed returns 'pass'."""
    baseline = _summary(4, T0, T1, 28.0, 100.0)
    previous = _summary(1, T1, T2, 28.0, 100.0)
    trial = _summary(2, T2, T2 + timedelta(hours=1), 28.0, 150.0)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "pass"


def test_speed_below_threshold() -> None:
    """proxy=149.99 vs previous=100 with n=1 returns 'speed'."""
    baseline = _summary(4, T0, T1, 28.0, 100.0)
    previous = _summary(1, T1, T2, 28.0, 100.0)
    trial = _summary(2, T2, T2 + timedelta(hours=1), 28.0, 149.99)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "speed"


def test_speed_at_threshold_passes() -> None:
    """Exactly 150 vs 100 with n=1 returns 'pass'."""
    baseline = _summary(4, T0, T1, 28.0, 100.0)
    previous = _summary(1, T1, T2, 28.0, 100.0)
    trial = _summary(2, T2, T2 + timedelta(hours=1), 28.0, 150.0)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "pass"


def test_dataclasses_replace_trial() -> None:
    """Use dataclasses.replace for a following equal window trial n=5."""
    baseline = _summary(4, T0, T1, 28.0, 100.0)
    previous = slot_report.Summary(
        n=4,
        start=T1,
        end=T2,
        comparable=True,
        completed=30,
        accepted=28,
        first=27,
        hourly=28.0,
        median=30.0,
        proxy=100.0,
        mix=MIX,
        memory="ok",
        chat="ok",
    )
    trial = replace(previous, n=5, start=T2, end=T2 + timedelta(hours=1), hourly=35.0, proxy=125.0)
    assert slot_report.compare_step(baseline, previous, trial, matched=True) == "pass"
