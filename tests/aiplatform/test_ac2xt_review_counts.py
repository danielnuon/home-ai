"""Tests for matched_quality rejecting booleans in the reviews field.

Tests that invalid reviews values (booleans, floats, strings, etc.) cause
matched_quality to return None without raising, and that valid values
produce correct fractions.
"""

import importlib
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_SCRIPT_DIR / "scripts" / "local-coder"))

slot_mix = importlib.import_module("slot_mix")

matched_quality = slot_mix.matched_quality

# ---------- Invalid reviews values (rejected) ----------

_INVALID_REVIEWS = [True, False, 1.0, 0.0, "1", None, -1, 4, []]


class TestInvalidReviewsBaseline:
    """Test that invalid reviews in baseline always returns None."""

    def test_invalid_reviews_all_values_return_none(self):
        """Every invalid reviews value on the baseline side returns None."""
        trial = {"R1": (3, 1)}
        for invalid_reviews in _INVALID_REVIEWS:
            baseline = {"R1": (3, invalid_reviews)}
            result = matched_quality(baseline, trial)
            assert result is None

    def test_invalid_reviews_on_trial_returns_none(self):
        """Every invalid reviews value on the trial side returns None."""
        baseline = {"R1": (3, 1)}
        for invalid_reviews in _INVALID_REVIEWS:
            trial = {"R1": (3, invalid_reviews)}
            result = matched_quality(baseline, trial)
            assert result is None


class TestInvalidReviewsMixedStratum:
    """Invalid pair on non-first row while first row is valid on same side."""

    def test_invalid_reviews_on_r0_valid_r1_returns_none(self):
        """R0 has invalid reviews but R1 is valid; returns None."""
        baseline = {"R0": (3, True), "R1": (3, 1)}
        trial = {"R0": (3, 1), "R1": (3, 1)}
        result = matched_quality(baseline, trial)
        assert result is None

    def test_invalid_reviews_on_r1_valid_r0_returns_none(self):
        """R1 has invalid reviews but R0 is valid; returns None."""
        baseline = {"R0": (3, 1), "R1": (3, False)}
        trial = {"R0": (3, 1), "R1": (3, 1)}
        result = matched_quality(baseline, trial)
        assert result is None


# ---------- Valid reviews values with exact fractions ----------


class TestValidReviewsR1Only:
    """Test matched_quality with reviews=0, 1, 3 on R1 only."""

    def test_reviews_zero_returns_zero(self):
        """reviews=0 gives fraction 0.0 on both sides."""
        baseline = {"R1": (3, 0)}
        trial = {"R1": (3, 0)}
        result = matched_quality(baseline, trial)
        assert result == (0.0, 0.0)

    def test_reviews_one_returns_one_third(self):
        """reviews=1 gives fraction 1/3 on both sides."""
        baseline = {"R1": (3, 1)}
        trial = {"R1": (3, 1)}
        result = matched_quality(baseline, trial)
        assert result == (1 / 3, 1 / 3)

    def test_reviews_three_returns_one(self):
        """reviews=3 (all reviewed) gives fraction 1.0 on both sides."""
        baseline = {"R1": (3, 3)}
        trial = {"R1": (3, 3)}
        result = matched_quality(baseline, trial)
        assert result == (1.0, 1.0)


class TestValidReviewsMixedStrata:
    """Test matched_quality with reviews=0, 1, 3 across two strata."""

    def test_reviews_zero_both_strata(self):
        """reviews=0 in both R0 and R1 gives 0.0 on both sides."""
        baseline = {"R0": (1, 0), "R1": (3, 0)}
        trial = {"R0": (1, 0), "R1": (3, 0)}
        result = matched_quality(baseline, trial)
        assert result == (0.0, 0.0)

    def test_reviews_one_both_strata(self):
        """reviews=1 in both R0 and R1 gives exact fractions."""
        baseline = {"R0": (1, 1), "R1": (3, 1)}
        trial = {"R0": (1, 1), "R1": (3, 1)}
        result = matched_quality(baseline, trial)
        # baseline: total_reviews=2, total_attempts=4 => 0.5
        # reweighted: (1/1 * 1/4) + (1/3 * 3/4) = 0.25 + 0.25 = 0.5
        assert result == (0.5, 0.5)

    def test_reviews_three_both_strata(self):
        """reviews=3 in R1 and reviews=1 in R0 gives exact fractions."""
        baseline = {"R0": (1, 1), "R1": (3, 3)}
        trial = {"R0": (1, 1), "R1": (3, 3)}
        result = matched_quality(baseline, trial)
        # baseline: total_reviews=4, total_attempts=4 => 1.0
        # reweighted: (1/1 * 1/4) + (3/3 * 3/4) = 0.25 + 0.75 = 1.0
        assert result == (1.0, 1.0)

    def test_mixed_reviews_different_values(self):
        """reviews differ between baseline and trial across strata."""
        baseline = {"R0": (1, 0), "R1": (3, 3)}
        trial = {"R0": (1, 1), "R1": (3, 1)}
        result = matched_quality(baseline, trial)
        # baseline: total_reviews=3, total_attempts=4 => 0.75
        # reweighted: (1/1 * 1/4) + (1/3 * 3/4) = 0.25 + 0.25 = 0.5
        assert result == (0.75, 0.5)
