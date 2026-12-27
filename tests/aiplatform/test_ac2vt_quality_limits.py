"""Tests for matched_quality and risk_mix in slot_mix.py."""

import importlib
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_SCRIPT_DIR / "scripts" / "local-coder"))

slot_mix = importlib.import_module("slot_mix")

matched_quality = slot_mix.matched_quality
risk_mix = slot_mix.risk_mix

BASELINE_R1 = {"R1": (1, 1)}

# ---------- matched_quality boundary tests ----------


class TestMatchedQualityR1Bounds:
    """Test matched_quality with one common R1 stratum and one side always (1,1)."""

    def test_both_sides_one_one_returns_exact(self):
        """When both baseline and trial are R1:(1,1) the result is (1.0, 1.0)."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result == (1.0, 1.0)

    def test_trial_max_valid_returns_float(self):
        """Trial with max valid pair (2**63-1, 2**63-1) against (1,1) baseline."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (2**63 - 1, 2**63 - 1)}
        result = matched_quality(baseline, trial)
        assert result is not None
        assert isinstance(result, tuple)
        assert len(result) == 2
        assert result[0] == 1.0
        assert result[1] == 1.0

    def test_baseline_max_valid_returns_float(self):
        """Baseline with max valid pair (2**63-1, 2**63-1) against (1,1) trial."""
        baseline = {"R1": (2**63 - 1, 2**63 - 1)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is not None
        assert isinstance(result, tuple)
        assert len(result) == 2
        assert result[0] == 1.0
        assert result[1] == 1.0

    def test_trial_exceeds_max_returns_none(self):
        """Trial with attempts > 2**63-1 returns None."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (2**63, 2**63)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_baseline_exceeds_max_returns_none(self):
        """Baseline with attempts > 2**63-1 returns None."""
        baseline = {"R1": (2**63, 2**63)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_trial_over_max_plus_one_returns_none(self):
        """Trial with attempts at 2**63+1 returns None."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (2**63 + 1, 2**63 + 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_baseline_over_max_plus_one_returns_none(self):
        """Baseline with attempts at 2**63+1 returns None."""
        baseline = {"R1": (2**63 + 1, 2**63 + 1)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_trial_negative_attempts_returns_none(self):
        """Trial with negative attempts returns None."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (-1, 0)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_baseline_negative_attempts_returns_none(self):
        """Baseline with negative attempts returns None."""
        baseline = {"R1": (-1, 0)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_trial_reviews_above_attempts_returns_none(self):
        """Trial with reviews > attempts returns None."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (5, 10)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_baseline_reviews_above_attempts_returns_none(self):
        """Baseline with reviews > attempts returns None."""
        baseline = {"R1": (5, 10)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_trial_zero_attempts_returns_none(self):
        """Trial with zero attempts returns None."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (0, 0)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_baseline_zero_attempts_returns_none(self):
        """Baseline with zero attempts returns None."""
        baseline = {"R1": (0, 0)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_trial_bool_attempts_returns_none(self):
        """Trial with bool (True) as attempts returns None."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (True, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_baseline_bool_attempts_returns_none(self):
        """Baseline with bool (True) as attempts returns None."""
        baseline = {"R1": (True, 1)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_trial_float_attempts_returns_none(self):
        """Trial with float as attempts returns None."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (1.5, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_baseline_float_attempts_returns_none(self):
        """Baseline with float as attempts returns None."""
        baseline = {"R1": (1.5, 1)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_trial_string_attempts_returns_none(self):
        """Trial with string as attempts returns None."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": ("1", 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_baseline_string_attempts_returns_none(self):
        """Baseline with string as attempts returns None."""
        baseline = {"R1": ("1", 1)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_exact_one_one_one_one(self):
        """Exact (1.0, 1.0) for (2**63-1, 2**63-1) on one side."""
        baseline = {"R1": (2**63 - 1, 2**63 - 1)}
        trial = {"R1": (2**63 - 1, 2**63 - 1)}
        result = matched_quality(baseline, trial)
        assert result == (1.0, 1.0)

    def test_trial_negative_reviews_returns_none(self):
        """Trial with negative reviews returns None."""
        baseline = {"R1": (1, 1)}
        trial = {"R1": (5, -1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_baseline_negative_reviews_returns_none(self):
        """Baseline with negative reviews returns None."""
        baseline = {"R1": (5, -1)}
        trial = {"R1": (1, 1)}
        result = matched_quality(baseline, trial)
        assert result is None


class TestMatchedQualityMismatchedKeys:
    """Test matched_quality with mismatched key sets."""

    def test_empty_baseline_returns_none(self):
        """Empty baseline returns None."""
        assert matched_quality({}, {"R1": (1, 1)}) is None

    def test_empty_trial_returns_none(self):
        """Empty trial returns None."""
        assert matched_quality({"R1": (1, 1)}, {}) is None

    def test_different_keys_returns_none(self):
        """Different key sets return None."""
        assert matched_quality({"R1": (1, 1)}, {"R0": (1, 1)}) is None

    def test_extra_keys_returns_none(self):
        """Extra keys in trial return None."""
        assert matched_quality({"R1": (1, 1)}, {"R1": (1, 1), "R0": (1, 1)}) is None


class TestMatchedQualityNonMapping:
    """Test matched_quality with non-mapping inputs."""

    def test_baseline_not_mapping_returns_none(self):
        """Non-mapping baseline returns None."""
        assert matched_quality([], {"R1": (1, 1)}) is None

    def test_trial_not_mapping_returns_none(self):
        """Non-mapping trial returns None."""
        assert matched_quality({"R1": (1, 1)}, []) is None


class TestMatchedQualityInvalidRiskKey:
    """Test matched_quality with invalid risk keys."""

    def test_invalid_risk_key_returns_none(self):
        """Invalid risk key in baseline returns None."""
        baseline = {"R9": (1, 1)}
        trial = {"R9": (1, 1)}
        assert matched_quality(baseline, trial) is None


# ---------- risk_mix tests ----------


class TestRiskMixBasic:
    """Test risk_mix with valid inputs."""

    def test_one_char_id_correct_row(self):
        """One correct first local code row with a one-character id."""
        rows = [
            {
                "id": "a",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
            }
        ]
        risks = {"a": "R1"}
        result = risk_mix(rows, risks)
        assert result == {"R1": (1, 1)}

    def test_zero_review_stratum_preserved(self):
        """A zero-review stratum is preserved in the output."""
        rows = [
            {
                "id": "b",
                "job": "code",
                "lane": "local",
                "result": "failed",
                "attempt": 1,
            }
        ]
        risks = {"b": "R1"}
        result = risk_mix(rows, risks)
        assert result == {"R1": (1, 0)}

    def test_multiple_risks_preserved(self):
        """Multiple risk strata are all preserved."""
        rows = [
            {
                "id": "a",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
            },
            {
                "id": "b",
                "job": "code",
                "lane": "local",
                "result": "failed",
                "attempt": 1,
            },
        ]
        risks = {"a": "R1", "b": "R0"}
        result = risk_mix(rows, risks)
        assert result == {"R1": (1, 1), "R0": (1, 0)}


class TestRiskMixNonStringJob:
    """Test risk_mix with non-string job alongside valid first attempt."""

    def test_non_string_job_ignored_with_valid_attempt(self):
        """Non-string job is ignored but valid first attempt still counted."""
        rows = [
            {
                "id": "x",
                "job": 123,
                "lane": "local",
                "result": "review",
                "attempt": 1,
            },
            {
                "id": "y",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
            },
        ]
        risks = {"x": "R1", "y": "R1"}
        result = risk_mix(rows, risks)
        assert result == {"R1": (1, 1)}

    def test_non_string_lane_ignored_with_valid_attempt(self):
        """Non-string lane is ignored but valid first attempt still counted."""
        rows = [
            {
                "id": "x",
                "job": "code",
                "lane": 123,
                "result": "review",
                "attempt": 1,
            },
            {
                "id": "y",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
            },
        ]
        risks = {"x": "R1", "y": "R1"}
        result = risk_mix(rows, risks)
        assert result == {"R1": (1, 1)}


class TestRiskMixNoFirstAttempts:
    """Test risk_mix when there are no first attempts."""

    def test_no_matching_rows_returns_none(self):
        """No matching rows returns None."""
        rows = [
            {
                "id": "a",
                "job": "code",
                "lane": "remote",
                "result": "review",
                "attempt": 1,
            }
        ]
        risks = {"a": "R1"}
        result = risk_mix(rows, risks)
        assert result is None

    def test_only_second_attempt_returns_none(self):
        """Only second attempt rows return None."""
        rows = [
            {
                "id": "a",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 2,
            }
        ]
        risks = {"a": "R1"}
        result = risk_mix(rows, risks)
        assert result is None

    def test_empty_rows_returns_none(self):
        """Empty rows return None."""
        result = risk_mix([], {"R1": "R1"})
        assert result is None


class TestRiskMixInvalidInputs:
    """Test risk_mix with invalid inputs."""

    def test_non_mapping_row_returns_none(self):
        """Non-mapping row returns None."""
        rows = ["not a mapping"]
        risks = {}
        result = risk_mix(rows, risks)
        assert result is None

    def test_missing_id_returns_none(self):
        """Row with missing id returns None."""
        rows = [
            {
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
            }
        ]
        risks = {}
        result = risk_mix(rows, risks)
        assert result is None

    def test_empty_id_returns_none(self):
        """Row with empty id returns None."""
        rows = [
            {
                "id": "",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
            }
        ]
        risks = {"": "R1"}
        result = risk_mix(rows, risks)
        assert result is None

    def test_duplicate_id_returns_none(self):
        """Duplicate id returns None."""
        rows = [
            {
                "id": "a",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
            },
            {
                "id": "a",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
            },
        ]
        risks = {"a": "R1"}
        result = risk_mix(rows, risks)
        assert result is None

    def test_invalid_risk_for_id_returns_none(self):
        """Row with id not in risks returns None."""
        rows = [
            {
                "id": "a",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
            }
        ]
        risks = {"b": "R1"}
        result = risk_mix(rows, risks)
        assert result is None

    def test_invalid_result_returns_none(self):
        """Row with invalid result returns None."""
        rows = [
            {
                "id": "a",
                "job": "code",
                "lane": "local",
                "result": "invalid",
                "attempt": 1,
            }
        ]
        risks = {"a": "R1"}
        result = risk_mix(rows, risks)
        assert result is None

    def test_non_int_attempt_returns_none(self):
        """Row with non-int attempt returns None."""
        rows = [
            {
                "id": "a",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1.5,
            }
        ]
        risks = {"a": "R1"}
        result = risk_mix(rows, risks)
        assert result is None

    def test_bool_attempt_returns_none(self):
        """Row with bool attempt returns None."""
        rows = [
            {
                "id": "a",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": True,
            }
        ]
        risks = {"a": "R1"}
        result = risk_mix(rows, risks)
        assert result is None
