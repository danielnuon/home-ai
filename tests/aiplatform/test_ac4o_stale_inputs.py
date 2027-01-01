"""Tests for stale and future trial evidence in slot_report.advise.

Verifies that unknown signals are forwarded when trial data is stale or future.
"""

import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

slot_report = importlib.import_module("slot_report")
from slot_summary import Summary  # type: ignore[import-not-found]

_SENTINEL: tuple[int, str] = (42, "sentinel")
_KWARGS: dict[str, Any] = {
    "matched": True,
    "ceiling": 8,
    "pin": None,
    "ready": 50,
    "elapsed": 86400,
    "locked": False,
}


def _summary(
    n: int,
    start: datetime,
    end: datetime,
    proxy: float = 100.0,
    hourly: float = 28.0,
    mix: dict[str, tuple[int, int]] | None = None,
    memory: str = "ok",
    chat: str = "ok",
) -> Summary:
    """Build a Summary with defaults suitable for advise tests."""
    if mix is None:
        mix = {"R1": (30, 27)}
    return Summary(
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
        mix=mix,
        memory=memory,
        chat=chat,
    )


def test_stale_and_future_forwards_unknown_signals() -> None:
    """Stale and future trials both forward unknown signals and sentinel."""
    base = datetime(2026, 1, 1, tzinfo=UTC)
    baseline = _summary(4, base, base + timedelta(hours=1))
    previous = _summary(4, base + timedelta(hours=1), base + timedelta(hours=2))
    trial = _summary(5, base + timedelta(hours=2), base + timedelta(hours=3))
    stale_now = trial.end - timedelta(microseconds=1)
    future_now = trial.end + timedelta(seconds=600, microseconds=1)
    with patch.object(slot_report.agent_slots, "recommend", return_value=_SENTINEL) as mock_rec:
        stale_result = slot_report.advise(baseline, previous, trial, now=stale_now, **_KWARGS)
        assert stale_result is _SENTINEL
        mock_rec.assert_called_once_with(
            current=5,
            ceiling=8,
            pin=None,
            ready=50,
            elapsed=86400,
            chat="unknown",
            memory="unknown",
            verdict="unknown",
            locked=False,
        )
        mock_rec.reset_mock()
        future_result = slot_report.advise(baseline, previous, trial, now=future_now, **_KWARGS)
        assert future_result is _SENTINEL
        mock_rec.assert_called_once_with(
            current=5,
            ceiling=8,
            pin=None,
            ready=50,
            elapsed=86400,
            chat="unknown",
            memory="unknown",
            verdict="unknown",
            locked=False,
        )


def test_fresh_boundaries_forward_ok_signals() -> None:
    """now=end and now=end+600s boundaries forward ok and pass signals."""
    base = datetime(2026, 1, 1, tzinfo=UTC)
    baseline = _summary(4, base, base + timedelta(hours=1))
    previous = _summary(4, base + timedelta(hours=1), base + timedelta(hours=2))
    trial = _summary(
        5, base + timedelta(hours=2), base + timedelta(hours=3), proxy=125.0, hourly=35.0
    )
    for now in (trial.end, trial.end + timedelta(seconds=600)):
        with patch.object(slot_report.agent_slots, "recommend", return_value=_SENTINEL) as mock_rec:
            result = slot_report.advise(baseline, previous, trial, now=now, **_KWARGS)
            assert result is _SENTINEL
            mock_rec.assert_called_once_with(
                current=5,
                ceiling=8,
                pin=None,
                ready=50,
                elapsed=86400,
                chat="ok",
                memory="ok",
                verdict="pass",
                locked=False,
            )


def test_n5_proxy_125_hourly_35() -> None:
    """N=5 trial with proxy=125.0 and hourly=35.0 forwards unknown when stale."""
    base = datetime(2026, 1, 1, tzinfo=UTC)
    baseline = _summary(4, base, base + timedelta(hours=1))
    previous = _summary(4, base + timedelta(hours=1), base + timedelta(hours=2))
    trial = _summary(5, base + timedelta(hours=2), base + timedelta(hours=3))
    trial = replace(trial, proxy=125.0, hourly=35.0)
    now = trial.end - timedelta(microseconds=1)
    with patch.object(slot_report.agent_slots, "recommend", return_value=_SENTINEL) as mock_rec:
        result = slot_report.advise(baseline, previous, trial, now=now, **_KWARGS)
        assert result is _SENTINEL
        mock_rec.assert_called_once_with(
            current=5,
            ceiling=8,
            pin=None,
            ready=50,
            elapsed=86400,
            chat="unknown",
            memory="unknown",
            verdict="unknown",
            locked=False,
        )
