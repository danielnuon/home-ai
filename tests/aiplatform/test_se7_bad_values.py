"""Tests for seeded_review.brake_results with malformed and edge-case inputs."""

import importlib
import sys

sys.path.insert(0, "scripts/local-coder")
seeded_review = importlib.import_module("seeded_review")


class TestBrakeResultsMalformed:
    """Reject non-mapping, absent, blank or non-string model in any row."""

    def test_non_mapping_input(self) -> None:
        """A non-mapping row is rejected."""
        results = ["not a mapping"]
        assert seeded_review.brake_results(results) == []

    def test_non_mapping_list(self) -> None:
        """A list among valid rows is rejected."""
        results = [{"model": "m1", "caught": True}, [1, 2]]
        assert seeded_review.brake_results(results) == []

    def test_non_mapping_int(self) -> None:
        """An integer among valid rows is rejected."""
        results = [{"model": "m1", "caught": True}, 42]
        assert seeded_review.brake_results(results) == []

    def test_non_mapping_none(self) -> None:
        """A None among valid rows is rejected."""
        results = [{"model": "m1", "caught": True}, None]
        assert seeded_review.brake_results(results) == []

    def test_absent_model_key(self) -> None:
        """Absent model key is rejected."""
        results = [{"caught": True}]
        assert seeded_review.brake_results(results) == []

    def test_blank_model(self) -> None:
        """Blank model string is rejected."""
        results = [{"model": "", "caught": True}]
        assert seeded_review.brake_results(results) == []

    def test_whitespace_model(self) -> None:
        """Whitespace-only model is rejected."""
        results = [{"model": "   ", "caught": True}]
        assert seeded_review.brake_results(results) == []

    def test_non_string_model_int(self) -> None:
        """Integer model is rejected."""
        results = [{"model": 123, "caught": True}]
        assert seeded_review.brake_results(results) == []

    def test_non_string_model_list(self) -> None:
        """List model is rejected."""
        results = [{"model": ["a"], "caught": True}]
        assert seeded_review.brake_results(results) == []

    def test_absent_caught_key(self) -> None:
        """Absent caught key is rejected."""
        results = [{"model": "m1"}]
        assert seeded_review.brake_results(results) == []

    def test_non_bool_caught(self) -> None:
        """Non-bool caught is rejected."""
        results = [{"model": "m1", "caught": 1}]
        assert seeded_review.brake_results(results) == []


class TestBrakeResultsDatedRows:
    """Validate dated rows: seed, day, caught types."""

    def test_non_string_seed_list(self) -> None:
        """Seed as a list is rejected."""
        results = [
            {"day": "2026-01-01", "seed": ["s1"], "model": "m1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == []

    def test_non_string_seed_int(self) -> None:
        """Seed as an integer is rejected."""
        results = [
            {"day": "2026-01-01", "seed": 42, "model": "m1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == []

    def test_whitespace_seed(self) -> None:
        """Whitespace-only seed is rejected."""
        results = [
            {"day": "2026-01-01", "seed": "  ", "model": "m1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == []

    def test_non_string_day(self) -> None:
        """Non-string day is rejected."""
        results = [
            {"day": 20260101, "seed": "s1", "model": "m1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == []

    def test_non_bool_caught_dated(self) -> None:
        """Non-bool caught in dated row is rejected."""
        results = [
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": "yes"},
        ]
        assert seeded_review.brake_results(results) == []

    def test_absent_day_key(self) -> None:
        """Missing day key in dated row is rejected."""
        results = [
            {"seed": "s1", "model": "m1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == []

    def test_absent_seed_key(self) -> None:
        """Missing seed key in dated row is rejected."""
        results = [
            {"day": "2026-01-01", "model": "m1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == []


class TestBrakeResultsPositiveControl:
    """Positive control: valid minimal and dated rows work correctly."""

    def test_minimal_example(self) -> None:
        """Minimal examples with only model and caught are preserved."""
        results = [
            {"model": "m1", "caught": True},
            {"model": "m1", "caught": False},
        ]
        assert seeded_review.brake_results(results) == [True, False]

    def test_minimal_latest_model_choice(self) -> None:
        """Only the latest model's results are returned."""
        results = [
            {"model": "old", "caught": True},
            {"model": "new", "caught": False},
            {"model": "new", "caught": True},
        ]
        assert seeded_review.brake_results(results) == [False, True]

    def test_valid_dated_rows(self) -> None:
        """Valid dated rows are processed correctly."""
        results = [
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": True},
            {"day": "2026-01-02", "seed": "s2", "model": "m1", "caught": False},
        ]
        assert seeded_review.brake_results(results) == [True, False]


class TestBrakeResultsConflictHandling:
    """Conflict handling: conflicting duplicates fail closed."""

    def test_conflicting_duplicates(self) -> None:
        """Conflicting duplicate day/seed pairs fail closed."""
        results = [
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": True},
            {"day": "2026-01-01", "seed": "s1", "model": "m1", "caught": False},
        ]
        assert seeded_review.brake_results(results) == []

    def test_mixed_minimal_and_dated_rows(self) -> None:
        """Mix of minimal and dated rows for same model returns []."""
        results = [
            {"model": "m", "caught": True},
            {"day": "2026-01-01", "seed": "s1", "model": "m", "caught": True},
        ]
        assert seeded_review.brake_results(results) == []

    def test_extra_key_in_row(self) -> None:
        """Row with extra key alongside model and caught returns []."""
        results = [{"model": "m", "caught": True, "x": 1}]
        assert seeded_review.brake_results(results) == []
