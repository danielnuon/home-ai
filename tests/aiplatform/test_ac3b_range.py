"""Tests for oversized/invalid measurement values in trial_verdict.

Validates that each numeric measurement independently returns 'unknown'
when set to extreme values (10**400, -1, True, NaN, infinity) and that
n=True and completed=True also return 'unknown'.
"""

import sys
from math import inf, nan
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

agent_slots = importlib.import_module("agent_slots")
trial_verdict = agent_slots.trial_verdict


def _valid_kwargs() -> dict:
    """Return a fresh valid kwargs dict for trial_verdict.

    Returns:
        A dict of keyword arguments suitable for trial_verdict.
    """
    return {
        "n": 4,
        "completed": 20,
        "comparable": True,
        "speed_ratio": 1.2,
        "hourly_ratio": 1.0,
        "baseline_pass": 0.70,
        "trial_pass": 0.70,
        "median_tps": 20.0,
    }


class TestOversizedMeasurements:
    """Each numeric measurement set to 10**400 should return 'unknown'."""

    @pytest.mark.parametrize(
        "field",
        ["speed_ratio", "hourly_ratio", "baseline_pass", "trial_pass", "median_tps"],
    )
    def test_value_10_to_400(self, field):
        """Oversized int 10**400 returns 'unknown'."""
        args = _valid_kwargs()
        args[field] = 10**400
        assert trial_verdict(**args) == "unknown"

    @pytest.mark.parametrize(
        "field",
        ["speed_ratio", "hourly_ratio", "baseline_pass", "trial_pass", "median_tps"],
    )
    def test_value_negative(self, field):
        """Negative value returns 'unknown'."""
        args = _valid_kwargs()
        args[field] = -1
        assert trial_verdict(**args) == "unknown"

    @pytest.mark.parametrize(
        "field",
        ["speed_ratio", "hourly_ratio", "baseline_pass", "trial_pass", "median_tps"],
    )
    def test_value_true(self, field):
        """Bool True returns 'unknown'."""
        args = _valid_kwargs()
        args[field] = True
        assert trial_verdict(**args) == "unknown"

    @pytest.mark.parametrize(
        "field",
        ["speed_ratio", "hourly_ratio", "baseline_pass", "trial_pass", "median_tps"],
    )
    def test_value_nan(self, field):
        """NaN returns 'unknown'."""
        args = _valid_kwargs()
        args[field] = nan
        assert trial_verdict(**args) == "unknown"

    @pytest.mark.parametrize(
        "field",
        ["speed_ratio", "hourly_ratio", "baseline_pass", "trial_pass", "median_tps"],
    )
    def test_value_infinity(self, field):
        """Infinity returns 'unknown'."""
        args = _valid_kwargs()
        args[field] = inf
        assert trial_verdict(**args) == "unknown"


class TestBoolInts:
    """n=True and completed=True should return 'unknown'."""

    def test_n_true(self):
        """n=True returns 'unknown'."""
        args = _valid_kwargs()
        args["n"] = True
        assert trial_verdict(**args) == "unknown"

    def test_completed_true(self):
        """completed=True returns 'unknown'."""
        args = _valid_kwargs()
        args["completed"] = True
        assert trial_verdict(**args) == "unknown"


class TestDecimalEquality:
    """Valid decimal equality case .67 to .62 returns 'pass'."""

    def test_decimal_pass(self):
        """baseline .62, trial .67 returns 'pass' when all other targets pass."""
        args = _valid_kwargs()
        args["baseline_pass"] = 0.62
        args["trial_pass"] = 0.67
        assert trial_verdict(**args) == "pass"
