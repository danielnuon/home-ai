"""Tests for the agent_slots.trial_verdict pure-computation function."""

import sys
from math import inf, nan
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

agent_slots = importlib.import_module("agent_slots")
trial_verdict = agent_slots.trial_verdict


def _defaults(n: int = 4, speed_ratio: float = 1.2) -> dict:
    """Return a valid kwargs dict for trial_verdict at count *n*.

    Args:
        n: Agent count (default 4).
        speed_ratio: Speed ratio (default 1.2).

    Returns:
        A dict of keyword arguments suitable for trial_verdict.
    """
    return {
        "n": n,
        "completed": 20,
        "comparable": True,
        "speed_ratio": speed_ratio,
        "hourly_ratio": 1.0,
        "baseline_pass": 0.70,
        "trial_pass": 0.70,
        "median_tps": 20.0,
    }


# ── unknown: invalid inputs ──────────────────────────────────────────


class TestUnknownInputs:
    """Inputs that should return 'unknown'."""

    @pytest.mark.parametrize("n", [0, 8, -1, 1.5, "4", None])
    def test_bad_n(self, n):
        """Invalid n values return 'unknown'."""
        args = _defaults()
        args["n"] = n
        assert trial_verdict(**args) == "unknown"

    @pytest.mark.parametrize("completed", [-1, 1.5, "20", None])
    def test_bad_completed(self, completed):
        """Invalid completed values return 'unknown'."""
        args = _defaults()
        args["completed"] = completed
        assert trial_verdict(**args) == "unknown"

    @pytest.mark.parametrize("comparable", [1, 0, True + 1, None])
    def test_bad_comparable(self, comparable):
        """Invalid comparable values return 'unknown'."""
        args = _defaults()
        args["comparable"] = comparable
        assert trial_verdict(**args) == "unknown"

    @pytest.mark.parametrize(
        "val",
        [nan, inf, "1.0", None, True],
    )
    def test_bad_float_arg(self, val):
        """Invalid float args return 'unknown'."""
        args = _defaults()
        for key in ("speed_ratio", "hourly_ratio", "baseline_pass", "trial_pass", "median_tps"):
            args[key] = val
            assert trial_verdict(**args) == "unknown"

    def test_negative_float_arg(self):
        """Negative float args should return 'unknown'."""
        args = _defaults()
        for key in ("speed_ratio", "hourly_ratio", "baseline_pass", "trial_pass", "median_tps"):
            args[key] = -1.0
            assert trial_verdict(**args) == "unknown"

    def test_pass_rate_over_one(self):
        """baseline_pass > 1 returns 'unknown'."""
        args = _defaults()
        args["baseline_pass"] = 1.1
        assert trial_verdict(**args) == "unknown"

    def test_trial_pass_over_one(self):
        """trial_pass > 1 returns 'unknown'."""
        args = _defaults()
        args["trial_pass"] = 1.1
        assert trial_verdict(**args) == "unknown"


# ── more-data: insufficient samples ──────────────────────────────────


class TestMoreData:
    """Insufficient or incomparable data returns 'more-data'."""

    def test_comparable_false(self):
        """comparable=False returns 'more-data'."""
        args = _defaults()
        args["comparable"] = False
        assert trial_verdict(**args) == "more-data"

    @pytest.mark.parametrize("completed", [0, 19])
    def test_completed_below_20(self, completed):
        """completed < 20 returns 'more-data'."""
        args = _defaults()
        args["completed"] = completed
        assert trial_verdict(**args) == "more-data"


# ── stream: median_tps < 15 ──────────────────────────────────────────


class TestStream:
    """median_tps below 15 returns 'stream'."""

    @pytest.mark.parametrize("median_tps", [14.99, 0.0])
    def test_below_15(self, median_tps):
        """median_tps below 15 returns 'stream'."""
        args = _defaults()
        args["median_tps"] = median_tps
        assert trial_verdict(**args) == "stream"

    def test_exactly_15(self):
        """median_tps exactly 15 does not return 'stream'."""
        args = _defaults()
        args["median_tps"] = 15.0
        assert trial_verdict(**args) != "stream"


# ── quality: trial_pass more than .05 below baseline ─────────────────


class TestQuality:
    """Quality check using Decimal string comparison."""

    def test_baseline_minus_trial_exactly_05(self):
        """Exactly .05 difference should NOT trigger quality."""
        args = _defaults(n=4)
        args["baseline_pass"] = 0.70
        args["trial_pass"] = 0.65
        assert trial_verdict(**args) != "quality"

    def test_baseline_minus_trial_over_05(self):
        """Difference over .05 should trigger quality."""
        args = _defaults(n=4)
        args["baseline_pass"] = 0.70
        args["trial_pass"] = 0.64
        assert trial_verdict(**args) == "quality"

    def test_boundary_67_vs_62(self):
        """Decimal boundary: .67 - .62 = .05 exactly → not quality."""
        args = _defaults(n=4)
        args["baseline_pass"] = 0.67
        args["trial_pass"] = 0.62
        assert trial_verdict(**args) != "quality"

    def test_boundary_67_vs_6199(self):
        """Decimal boundary: .67 - .6199 = .0501 → quality."""
        args = _defaults(n=4)
        args["baseline_pass"] = 0.67
        args["trial_pass"] = 0.6199
        assert trial_verdict(**args) == "quality"

    def test_half_above_baseline_allowed(self):
        """Trial .50 above baseline is fine."""
        args = _defaults(n=4)
        args["baseline_pass"] = 0.50
        args["trial_pass"] = 1.0
        assert trial_verdict(**args) != "quality"


# ── hourly: hourly_ratio < 1 ─────────────────────────────────────────


class TestHourly:
    """hourly_ratio below 1 returns 'hourly'."""

    @pytest.mark.parametrize("hourly_ratio", [0.99, 0.0])
    def test_below_1(self, hourly_ratio):
        """hourly_ratio below 1 returns 'hourly'."""
        args = _defaults()
        args["hourly_ratio"] = hourly_ratio
        assert trial_verdict(**args) == "hourly"

    def test_exactly_1(self):
        """hourly_ratio exactly 1 does not return 'hourly'."""
        args = _defaults()
        args["hourly_ratio"] = 1.0
        assert trial_verdict(**args) != "hourly"


# ── speed: speed_ratio < 1 + 0.5/n ──────────────────────────────────


class TestSpeed:
    """speed_ratio below 1 + 0.5/n returns 'speed'."""

    def test_n4_speed_1125(self):
        """n=4: threshold = 1 + 0.5/4 = 1.125. Equal → not speed."""
        args = _defaults(n=4)
        args["speed_ratio"] = 1.125
        assert trial_verdict(**args) != "speed"

    def test_n4_speed_below_1125(self):
        """n=4: ratio 1.12 < 1.125 → speed."""
        args = _defaults(n=4)
        args["speed_ratio"] = 1.12
        assert trial_verdict(**args) == "speed"

    def test_n5_speed_110(self):
        """n=5: threshold = 1 + 0.5/5 = 1.10. Equal → not speed."""
        args = _defaults(n=5)
        args["speed_ratio"] = 1.10
        assert trial_verdict(**args) != "speed"

    def test_n5_speed_below_110(self):
        """n=5: ratio 1.09 < 1.10 → speed."""
        args = _defaults(n=5)
        args["speed_ratio"] = 1.09
        assert trial_verdict(**args) == "speed"


# ── pass: all checks above ───────────────────────────────────────────


class TestPass:
    """All thresholds met → 'pass'."""

    def test_all_good_n4(self):
        """n=4 with defaults passes."""
        assert trial_verdict(**_defaults(n=4)) == "pass"

    def test_all_good_n5(self):
        """n=5 with defaults passes."""
        assert trial_verdict(**_defaults(n=5)) == "pass"

    def test_all_good_n1(self):
        """n=1: threshold = 1.5, so need speed_ratio >= 1.5."""
        assert trial_verdict(**_defaults(n=1, speed_ratio=1.5)) == "pass"

    def test_all_good_n7(self):
        """n=7: threshold = 1 + 0.5/7 ≈ 1.0714."""
        assert trial_verdict(**_defaults(n=7, speed_ratio=1.08)) == "pass"


# ── 19 vs 20 completions ─────────────────────────────────────────────


class TestCompletionBoundary:
    """Boundary at completed=20."""

    def test_19_completions(self):
        """19 completions → 'more-data'."""
        args = _defaults(n=4)
        args["completed"] = 19
        assert trial_verdict(**args) == "more-data"

    def test_20_completions(self):
        """20 completions → pass."""
        args = _defaults(n=4)
        args["completed"] = 20
        assert trial_verdict(**args) == "pass"


# ── 15 vs 14.99 median_tps ───────────────────────────────────────────


class TestMedianTpsBoundary:
    """Boundary at median_tps=15."""

    def test_15_tps(self):
        """median_tps=15 → not 'stream'."""
        args = _defaults()
        args["median_tps"] = 15.0
        assert trial_verdict(**args) != "stream"

    def test_1499_tps(self):
        """median_tps=14.99 → 'stream'."""
        args = _defaults()
        args["median_tps"] = 14.99
        assert trial_verdict(**args) == "stream"
