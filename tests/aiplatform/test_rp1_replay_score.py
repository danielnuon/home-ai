"""Tests for scripts/local-coder/replay.py score function."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))

import importlib

replay = importlib.import_module("replay")


def _row(
    verdict: str = "approved",
    merged: bool = True,
    review_fixes: int = 0,
    minutes: float = 10.0,
) -> dict[str, object]:
    """Build a valid row dict."""
    return {
        "verdict": verdict,
        "merged": merged,
        "review_fixes": review_fixes,
        "minutes": minutes,
    }


class TestScoreBasic:
    """Basic score behaviour."""

    def test_empty_returns_zeroes(self) -> None:
        """Empty input returns three zeroes."""
        assert replay.score([]) == {
            "accepted": 0.0,
            "review_fixes": 0.0,
            "minutes": 0.0,
        }

    def test_single_approved_merged_no_fixes(self) -> None:
        """Single approved+merged row yields accepted=1.0."""
        result = replay.score([_row()])
        assert result == {"accepted": 1.0, "review_fixes": 0.0, "minutes": 10.0}

    def test_single_parked(self) -> None:
        """Single parked row yields accepted=0.0."""
        result = replay.score([_row(verdict="parked")])
        assert result == {"accepted": 0.0, "review_fixes": 0.0, "minutes": 10.0}

    def test_single_changes_not_merged(self) -> None:
        """Single changes+not-merged row yields accepted=0.0."""
        result = replay.score([_row(verdict="changes", merged=False)])
        assert result == {"accepted": 0.0, "review_fixes": 0.0, "minutes": 10.0}

    def test_single_with_fixes(self) -> None:
        """Single row with fixes yields review_fixes=1.0."""
        result = replay.score([_row(review_fixes=2)])
        assert result == {"accepted": 0.0, "review_fixes": 1.0, "minutes": 10.0}

    def test_mixed_rows(self) -> None:
        """Mixed rows compute correct fractions and total minutes."""
        rows = [
            _row(),  # approved, merged, 0 fixes
            _row(verdict="changes"),  # not approved
            _row(merged=False),  # not merged
            _row(review_fixes=1),  # has fix
            _row(verdict="parked"),  # parked
        ]
        result = replay.score(rows)
        assert result["accepted"] == pytest.approx(1 / 5)
        assert result["review_fixes"] == pytest.approx(1 / 5)
        assert result["minutes"] == pytest.approx(50.0)


class TestScoreValidation:
    """Validation of input fields."""

    def test_missing_verdict(self) -> None:
        """Missing verdict raises ValueError."""
        with pytest.raises(ValueError, match="Missing field"):
            replay.score([{"merged": True, "review_fixes": 0, "minutes": 1}])

    def test_missing_merged(self) -> None:
        """Missing merged raises ValueError."""
        with pytest.raises(ValueError, match="Missing field"):
            replay.score([{"verdict": "approved", "review_fixes": 0, "minutes": 1}])

    def test_missing_review_fixes(self) -> None:
        """Missing review_fixes raises ValueError."""
        with pytest.raises(ValueError, match="Missing field"):
            replay.score([{"verdict": "approved", "merged": True, "minutes": 1}])

    def test_missing_minutes(self) -> None:
        """Missing minutes raises ValueError."""
        with pytest.raises(ValueError, match="Missing field"):
            replay.score([{"verdict": "approved", "merged": True, "review_fixes": 0}])

    def test_invalid_verdict(self) -> None:
        """Invalid verdict raises ValueError."""
        with pytest.raises(ValueError, match="Invalid verdict"):
            replay.score([_row(verdict="bogus")])

    def test_merged_as_int_raises(self) -> None:
        """Merged as int raises ValueError."""
        with pytest.raises(ValueError, match="merged must be bool"):
            replay.score([_row(merged=1)])

    def test_merged_as_bool_true(self) -> None:
        """Merged as True is accepted (bool is bool)."""
        result = replay.score([_row(merged=True)])
        assert result["accepted"] == 1.0

    def test_review_fixes_as_bool_raises(self) -> None:
        """review_fixes as bool raises ValueError."""
        with pytest.raises(ValueError, match="review_fixes must be non-negative int"):
            replay.score([_row(review_fixes=True)])

    def test_review_fixes_negative_raises(self) -> None:
        """Negative review_fixes raises ValueError."""
        with pytest.raises(ValueError, match="review_fixes must be non-negative"):
            replay.score([_row(review_fixes=-1)])

    def test_minutes_as_bool_raises(self) -> None:
        """Minutes as bool raises ValueError."""
        with pytest.raises(ValueError, match="minutes must be number"):
            replay.score([_row(minutes=True)])

    def test_minutes_negative_raises(self) -> None:
        """Negative minutes raises ValueError."""
        with pytest.raises(ValueError, match="minutes must be non-negative"):
            replay.score([_row(minutes=-1)])

    def test_minutes_infinity_raises(self) -> None:
        """Infinity minutes raises ValueError."""
        with pytest.raises(ValueError, match="minutes must be finite"):
            replay.score([_row(minutes=float("inf"))])

    def test_minutes_nan_raises(self) -> None:
        """NaN minutes raises ValueError."""
        with pytest.raises(ValueError, match="minutes must be finite"):
            replay.score([_row(minutes=float("nan"))])

    def test_minutes_string_raises(self) -> None:
        """String minutes raises ValueError."""
        with pytest.raises(ValueError, match="minutes must be number"):
            replay.score([_row(minutes="10")])


class TestScoreProperties:
    """Property-based tests."""

    def _valid_rows(self, n: int) -> list[dict[str, object]]:
        """Generate n valid rows."""
        verdicts = ["approved", "changes", "parked"]
        return [
            {
                "verdict": verdicts[i % 3],
                "merged": i % 2 == 0,
                "review_fixes": i % 4,
                "minutes": 5.0 + i,
            }
            for i in range(n)
        ]

    @pytest.mark.parametrize("n", [1, 5, 10, 20, 50])
    def test_reversing_rows_preserves_scores(self, n: int) -> None:
        """Reversing rows preserves all scores."""
        rows = self._valid_rows(n)
        result_fwd = replay.score(rows)
        result_rev = replay.score(list(reversed(rows)))
        assert result_fwd["accepted"] == pytest.approx(result_rev["accepted"])
        assert result_fwd["review_fixes"] == pytest.approx(result_rev["review_fixes"])
        assert result_fwd["minutes"] == pytest.approx(result_rev["minutes"])

    @pytest.mark.parametrize("n", [1, 5, 10, 20, 50])
    def test_shares_within_bounds(self, n: int) -> None:
        """Accepted and review_fixes shares stay within [0, 1]."""
        rows = self._valid_rows(n)
        result = replay.score(rows)
        assert 0.0 <= result["accepted"] <= 1.0
        assert 0.0 <= result["review_fixes"] <= 1.0

    def test_no_mutation(self) -> None:
        """Score does not mutate input rows."""
        rows = [
            _row(verdict="approved", merged=True, review_fixes=0, minutes=5.0),
            _row(verdict="parked", merged=False, review_fixes=3, minutes=15.0),
        ]
        original = copy.deepcopy(rows)
        replay.score(rows)
        assert rows == original
