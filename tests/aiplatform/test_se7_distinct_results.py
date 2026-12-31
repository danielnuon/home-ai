"""Tests for seeded_review.brake_results with ordinary day/seed/caught rows."""

import importlib
import sys

sys.path.insert(0, "scripts/local-coder")
seeded_review = importlib.import_module("seeded_review")


class TestBrakeResultsOrdinary:
    """Test brake_results with ordinary rows that have day/seed/caught keys."""

    def test_newest_model_before_collapse(self) -> None:
        """Newest model is selected before collapsing duplicates."""
        results = [
            {"day": "2026-01-01", "seed": "s1", "model": "old", "caught": True},
            {"day": "2026-01-02", "seed": "s1", "model": "new", "caught": False},
            {"day": "2026-01-02", "seed": "s2", "model": "new", "caught": True},
        ]
        assert seeded_review.brake_results(results) == [False, True]

    def test_reversed_days(self) -> None:
        """Days in reverse order are sorted chronologically."""
        results = [
            {"day": "2026-01-03", "seed": "s1", "model": "m1", "caught": True},
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": False},
            {"day": "2026-01-02", "seed": "s1", "model": "m1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == [False, True, True]

    def test_duplicate_retries(self) -> None:
        """Duplicate retries for same day and seed keep the first value."""
        results = [
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": True},
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == [True]

    def test_conflicting_repeated_day_and_seed(self) -> None:
        """Conflicting repeated day and seed fails closed."""
        results = [
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": True},
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": False},
        ]
        assert seeded_review.brake_results(results) == []

    def test_missing_one_key(self) -> None:
        """Missing one key fails closed."""
        results = [
            {"day": "2026-01-01", "seed": "s1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == []

    def test_invalid_caught(self) -> None:
        """Invalid caught value fails closed."""
        results = [
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": 1},
        ]
        assert seeded_review.brake_results(results) == []
