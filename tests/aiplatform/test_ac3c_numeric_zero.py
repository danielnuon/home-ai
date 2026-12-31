"""Tests for trial_verdict with measured zero and near-zero numeric inputs."""

import sys
from math import inf, nan
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

agent_slots = importlib.import_module("agent_slots")
trial_verdict = agent_slots.trial_verdict


def _base_kwargs() -> dict:
    """Return a valid kwargs dict for trial_verdict with n=4 defaults."""
    return {
        "n": 4,
        "completed": 20,
        "comparable": True,
        "speed_ratio": 1.25,
        "hourly_ratio": 1.0,
        "baseline_pass": 0.0,
        "trial_pass": 0.0,
        "median_tps": 20.0,
    }


class TestMeasuredIntegerZero:
    """Integer zero in each measurement slot should be accepted."""

    def test_int_zero_speed_ratio(self):
        """speed_ratio=0 (int) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["speed_ratio"] = 0
        assert trial_verdict(**args) == "speed"

    def test_int_zero_hourly_ratio(self):
        """hourly_ratio=0 (int) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["hourly_ratio"] = 0
        assert trial_verdict(**args) == "hourly"

    def test_int_zero_baseline_pass(self):
        """baseline_pass=0 (int) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["baseline_pass"] = 0
        assert trial_verdict(**args) == "pass"

    def test_int_zero_trial_pass(self):
        """trial_pass=0 (int) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["trial_pass"] = 0
        assert trial_verdict(**args) == "pass"

    def test_int_zero_median_tps(self):
        """median_tps=0 (int) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["median_tps"] = 0
        assert trial_verdict(**args) == "stream"


class TestMeasuredFloatZero:
    """Float zero in each measurement slot should be accepted."""

    def test_float_zero_speed_ratio(self):
        """speed_ratio=0.0 (float) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["speed_ratio"] = 0.0
        assert trial_verdict(**args) == "speed"

    def test_float_zero_hourly_ratio(self):
        """hourly_ratio=0.0 (float) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["hourly_ratio"] = 0.0
        assert trial_verdict(**args) == "hourly"

    def test_float_zero_baseline_pass(self):
        """baseline_pass=0.0 (float) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["baseline_pass"] = 0.0
        assert trial_verdict(**args) == "pass"

    def test_float_zero_trial_pass(self):
        """trial_pass=0.0 (float) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["trial_pass"] = 0.0
        assert trial_verdict(**args) == "pass"

    def test_float_zero_median_tps(self):
        """median_tps=0.0 (float) is accepted as a valid non-negative number."""
        args = _base_kwargs()
        args["median_tps"] = 0.0
        assert trial_verdict(**args) == "stream"


class TestAllZerosInt:
    """All-zero integer inputs should produce a deterministic result."""

    def test_all_int_zeros(self):
        """All measurement slots as int 0: median_tps=0 → stream."""
        args = _base_kwargs()
        args["speed_ratio"] = 0
        args["hourly_ratio"] = 0
        args["baseline_pass"] = 0
        args["trial_pass"] = 0
        args["median_tps"] = 0
        assert trial_verdict(**args) == "stream"


class TestAllZerosFloat:
    """All-zero float inputs should produce a deterministic result."""

    def test_all_float_zeros(self):
        """All measurement slots as float 0.0: median_tps=0 → stream."""
        args = _base_kwargs()
        args["speed_ratio"] = 0.0
        args["hourly_ratio"] = 0.0
        args["baseline_pass"] = 0.0
        args["trial_pass"] = 0.0
        args["median_tps"] = 0.0
        assert trial_verdict(**args) == "stream"


class TestMedianTpsZero:
    """median_tps=0 should produce stream verdict."""

    def test_median_tps_zero_int(self):
        """median_tps=0 (int) → stream."""
        args = _base_kwargs()
        args["median_tps"] = 0
        assert trial_verdict(**args) == "stream"

    def test_median_tps_zero_float(self):
        """median_tps=0.0 (float) → stream."""
        args = _base_kwargs()
        args["median_tps"] = 0.0
        assert trial_verdict(**args) == "stream"


class TestHourlyRatioZero:
    """hourly_ratio=0 should produce hourly verdict (when other checks pass)."""

    def test_hourly_ratio_zero(self):
        """hourly_ratio=0 with median_tps>=15 → hourly."""
        args = _base_kwargs()
        args["hourly_ratio"] = 0
        assert trial_verdict(**args) == "hourly"


class TestSpeedRatioZero:
    """speed_ratio=0 should produce speed verdict (when other checks pass)."""

    def test_speed_ratio_zero(self):
        """speed_ratio=0 with median_tps>=15, hourly>=1 → speed."""
        args = _base_kwargs()
        args["speed_ratio"] = 0
        assert trial_verdict(**args) == "speed"


class TestQualityBaselinePassOne:
    """baseline_pass=1 and trial_pass=0 should produce quality verdict."""

    def test_quality_baseline_pass_one_trial_pass_zero(self):
        """baseline_pass=1, trial_pass=0 → quality."""
        args = _base_kwargs()
        args["baseline_pass"] = 1.0
        args["trial_pass"] = 0.0
        assert trial_verdict(**args) == "quality"


class TestTinyPositiveSpeedRatio:
    """Tiny strictly positive speed_ratio should produce speed verdict."""

    def test_speed_ratio_0001(self):
        """speed_ratio=0.0001 → speed (below threshold 1.125 for n=4)."""
        args = _base_kwargs()
        args["speed_ratio"] = 0.0001
        assert trial_verdict(**args) == "speed"


class TestNegativeSpeedRatio:
    """Negative speed_ratio should produce unknown verdict."""

    def test_negative_speed_ratio(self):
        """speed_ratio=-0.1 → unknown."""
        args = _base_kwargs()
        args["speed_ratio"] = -0.1
        assert trial_verdict(**args) == "unknown"


class TestNegativeValuesUnknown:
    """Negative values in any float parameter should produce unknown."""

    def test_negative_hourly_ratio(self):
        """hourly_ratio=-1 → unknown."""
        args = _base_kwargs()
        args["hourly_ratio"] = -1.0
        assert trial_verdict(**args) == "unknown"

    def test_negative_baseline_pass(self):
        """baseline_pass=-0.1 → unknown."""
        args = _base_kwargs()
        args["baseline_pass"] = -0.1
        assert trial_verdict(**args) == "unknown"

    def test_negative_trial_pass(self):
        """trial_pass=-0.1 → unknown."""
        args = _base_kwargs()
        args["trial_pass"] = -0.1
        assert trial_verdict(**args) == "unknown"

    def test_negative_median_tps(self):
        """median_tps=-1 → unknown."""
        args = _base_kwargs()
        args["median_tps"] = -1.0
        assert trial_verdict(**args) == "unknown"


class TestIntegerTooLargeForFloatConversion:
    """Integers too large for float conversion should produce unknown."""

    def test_speed_ratio_too_large(self):
        """speed_ratio=int > sys.float_info.max → unknown."""
        args = _base_kwargs()
        args["speed_ratio"] = 10**309
        assert trial_verdict(**args) == "unknown"

    def test_hourly_ratio_too_large(self):
        """hourly_ratio=int > sys.float_info.max → unknown."""
        args = _base_kwargs()
        args["hourly_ratio"] = 10**309
        assert trial_verdict(**args) == "unknown"

    def test_baseline_pass_too_large(self):
        """baseline_pass=int > sys.float_info.max → unknown."""
        args = _base_kwargs()
        args["baseline_pass"] = 10**309
        assert trial_verdict(**args) == "unknown"

    def test_trial_pass_too_large(self):
        """trial_pass=int > sys.float_info.max → unknown."""
        args = _base_kwargs()
        args["trial_pass"] = 10**309
        assert trial_verdict(**args) == "unknown"

    def test_median_tps_too_large(self):
        """median_tps=int > sys.float_info.max → unknown."""
        args = _base_kwargs()
        args["median_tps"] = 10**309
        assert trial_verdict(**args) == "unknown"


class TestStatePreservation:
    """Verify that trial_verdict is stateless and preserves state."""

    def test_no_state_between_calls(self):
        """Multiple calls with same inputs produce same results."""
        args = _base_kwargs()
        result1 = trial_verdict(**args)
        result2 = trial_verdict(**args)
        assert result1 == result2

    def test_no_state_between_calls_with_zeros(self):
        """Multiple calls with all-zero inputs produce same results."""
        args = _base_kwargs()
        args["speed_ratio"] = 0
        args["hourly_ratio"] = 0
        args["baseline_pass"] = 0
        args["trial_pass"] = 0
        args["median_tps"] = 0
        result1 = trial_verdict(**args)
        result2 = trial_verdict(**args)
        assert result1 == result2 == "stream"


class TestInfAndNan:
    """Infinite and NaN values should produce unknown verdict."""

    def test_inf_speed_ratio(self):
        """speed_ratio=inf → unknown."""
        args = _base_kwargs()
        args["speed_ratio"] = inf
        assert trial_verdict(**args) == "unknown"

    def test_nan_speed_ratio(self):
        """speed_ratio=nan → unknown."""
        args = _base_kwargs()
        args["speed_ratio"] = nan
        assert trial_verdict(**args) == "unknown"
