"""Tests for the _classify fallthrough to cooldown and single-step advice.

Validates that recommend correctly falls through _classify returning None
to _hold_reason for all-good signals, and tests trial_verdict feeding.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

agent_slots = importlib.import_module("agent_slots")
recommend = agent_slots.recommend
trial_verdict = agent_slots.trial_verdict


class TestAllGoodFallthrough:
    """Green settings fall through _classify to _hold_reason correctly."""

    @pytest.mark.parametrize(
        "current",
        [1, 2, 3, 4, 5, 6, 7],
    )
    def test_below_ceiling_yields_trial(self, current: int) -> None:
        """Below ceiling with green settings returns (current+1, 'trial')."""
        result = recommend(
            current=current,
            ceiling=8,
            pin=None,
            ready=1,
            elapsed=1800,
            chat="ok",
            memory="ok",
            verdict="pass",
            locked=False,
        )
        assert result == (current + 1, "trial")

    def test_at_ceiling_yields_ceiling(self) -> None:
        """At ceiling with green settings returns (8, 'ceiling')."""
        result = recommend(
            current=8,
            ceiling=8,
            pin=None,
            ready=1,
            elapsed=1800,
            chat="ok",
            memory="ok",
            verdict="pass",
            locked=False,
        )
        assert result == (8, "ceiling")


class TestTrialVerdictFeeding:
    """Test trial_verdict output feeding into recommend."""

    @pytest.mark.parametrize(
        "speed_ratio, hourly_ratio, elapsed, ready, expected_reason",
        [
            (2.0, 2.0, 1800, 1, "trial"),
            (0.5, 2.0, 1800, 1, "speed"),
            (2.0, 0.5, 1800, 1, "hourly"),
        ],
    )
    def test_verdict_from_trial_verdict(
        self,
        speed_ratio: float,
        hourly_ratio: float,
        elapsed: int,
        ready: int,
        expected_reason: str,
    ) -> None:
        """Verdict from trial_verdict produces correct recommend result."""
        tv = trial_verdict(
            n=4,
            completed=20,
            comparable=True,
            speed_ratio=speed_ratio,
            hourly_ratio=hourly_ratio,
            baseline_pass=0.9,
            trial_pass=0.9,
            median_tps=20.0,
        )
        result = recommend(
            current=4,
            ceiling=8,
            pin=None,
            ready=ready,
            elapsed=elapsed,
            chat="ok",
            memory="ok",
            verdict=tv,
            locked=False,
        )
        assert result[1] == expected_reason


class TestLockedCase:
    """Test a locked case falls through to locked reason."""

    def test_locked_returns_locked(self) -> None:
        """Locked with green settings returns (current, 'locked')."""
        result = recommend(
            current=4,
            ceiling=8,
            pin=None,
            ready=1,
            elapsed=1800,
            chat="ok",
            memory="ok",
            verdict="pass",
            locked=True,
        )
        assert result == (4, "locked")
