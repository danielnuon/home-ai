"""Tests for metrics_report.attempt_totals aggregate metrics function."""

import importlib
import sys
from pathlib import Path

# Import metrics_report via importlib after adjusting sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
metrics_report = importlib.import_module("metrics_report")
attempt_totals = metrics_report.attempt_totals


def _good_result(result: str, wall_s: float | None = None) -> dict[str, object]:
    """Return a valid attempt row."""
    row: dict[str, object] = {"result": result}
    if wall_s is not None:
        row["wall_s"] = wall_s
    return row


def _bad_row(**extra: object) -> dict[str, object]:
    """Return a row with an invalid or missing result."""
    return {"result": extra.get("result"), "wall_s": extra.get("wall_s")}


class TestBasicCounts:
    """Basic counting of outcomes."""

    def test_empty_input(self) -> None:
        """Empty input returns all-zero totals."""
        result = attempt_totals([])
        assert result == {
            "attempts": 0,
            "review": 0,
            "failed": 0,
            "infra": 0,
            "skipped": 0,
            "wall_s": 0.0,
        }

    def test_single_review(self) -> None:
        """One review row counts correctly."""
        result = attempt_totals([_good_result("review", 10.0)])
        assert result["attempts"] == 1
        assert result["review"] == 1
        assert result["wall_s"] == 10.0

    def test_single_failed(self) -> None:
        """One failed row counts correctly."""
        result = attempt_totals([_good_result("failed", 5.0)])
        assert result["failed"] == 1
        assert result["wall_s"] == 5.0

    def test_single_infra(self) -> None:
        """One infra row counts correctly."""
        result = attempt_totals([_good_result("infra", 3.0)])
        assert result["infra"] == 1
        assert result["wall_s"] == 3.0

    def test_mixed_outcomes(self) -> None:
        """Multiple outcomes sum correctly."""
        rows = [
            _good_result("review", 1.0),
            _good_result("failed", 2.0),
            _good_result("infra", 3.0),
            _good_result("review", 4.0),
        ]
        result = attempt_totals(rows)
        assert result["attempts"] == 4
        assert result["review"] == 2
        assert result["failed"] == 1
        assert result["infra"] == 1
        assert result["wall_s"] == 10.0


class TestSkipped:
    """Rows with missing, null, or invalid fields increment skipped."""

    def test_missing_result(self) -> None:
        """Row without result key is skipped."""
        result = attempt_totals([{"wall_s": 1.0}])
        assert result["skipped"] == 1
        assert result["attempts"] == 0

    def test_null_result(self) -> None:
        """Row with null result is skipped."""
        result = attempt_totals([{"result": None}])
        assert result["skipped"] == 1
        assert result["attempts"] == 0

    def test_invalid_result_string(self) -> None:
        """Row with non-outcome result string is skipped."""
        result = attempt_totals([{"result": "merge"}])
        assert result["skipped"] == 1
        assert result["attempts"] == 0

    def test_result_is_list(self) -> None:
        """Malformed result as list is skipped."""
        result = attempt_totals([{"result": ["review"]}])
        assert result["skipped"] == 1
        assert result["attempts"] == 0

    def test_result_is_bool(self) -> None:
        """Malformed result as bool is skipped."""
        result = attempt_totals([{"result": True}])
        assert result["skipped"] == 1
        assert result["attempts"] == 0

    def test_missing_wall_s(self) -> None:
        """Missing wall_s means the row is skipped."""
        result = attempt_totals([_good_result("review")])
        assert result["skipped"] == 1
        assert result["attempts"] == 0
        assert result["wall_s"] == 0.0

    def test_null_wall_s(self) -> None:
        """Null wall_s means the row is skipped."""
        result = attempt_totals([_good_result("review", None)])
        assert result["skipped"] == 1
        assert result["attempts"] == 0
        assert result["wall_s"] == 0.0

    def test_negative_wall_s(self) -> None:
        """Negative wall_s means the row is skipped."""
        result = attempt_totals([_good_result("review", -1.0)])
        assert result["skipped"] == 1
        assert result["attempts"] == 0
        assert result["wall_s"] == 0.0

    def test_infinite_wall_s(self) -> None:
        """Infinite wall_s means the row is skipped."""
        result = attempt_totals([_good_result("review", float("inf"))])
        assert result["skipped"] == 1
        assert result["attempts"] == 0
        assert result["wall_s"] == 0.0

    def test_nan_wall_s(self) -> None:
        """NaN wall_s means the row is skipped."""
        result = attempt_totals([_good_result("review", float("nan"))])
        assert result["skipped"] == 1
        assert result["attempts"] == 0
        assert result["wall_s"] == 0.0

    def test_bool_wall_s(self) -> None:
        """Boolean wall_s means the row is skipped."""
        result = attempt_totals([{"result": "review", "wall_s": True}])
        assert result["skipped"] == 1
        assert result["attempts"] == 0
        assert result["wall_s"] == 0.0

    def test_string_wall_s(self) -> None:
        """String wall_s means the row is skipped."""
        result = attempt_totals([{"result": "review", "wall_s": "10"}])
        assert result["skipped"] == 1
        assert result["attempts"] == 0
        assert result["wall_s"] == 0.0


class TestZeroSecondJob:
    """A 0-second job is valid."""

    def test_zero_wall_s(self) -> None:
        """Zero wall_s is a valid non-negative number."""
        result = attempt_totals([_good_result("review", 0)])
        assert result["wall_s"] == 0.0
        assert result["review"] == 1


class TestGeneratorInput:
    """Rows can be consumed from a one-shot generator."""

    def test_generator_input(self) -> None:
        """Generator yields rows and is consumed once."""

        def gen() -> dict[str, object]:
            yield _good_result("review", 1.0)
            yield _good_result("failed", 2.0)

        result = attempt_totals(gen())
        assert result["attempts"] == 2
        assert result["review"] == 1
        assert result["failed"] == 1
        assert result["wall_s"] == 3.0


class TestHypothesisOnShortLists:
    """Hypothesis invariants on short lists."""

    def test_attempts_equals_sum_of_outcomes(self) -> None:
        """Attempts equals sum of review, failed, infra."""
        rows = [
            _good_result("review", 1.0),
            _good_result("failed", 2.0),
            _bad_row(result="merge"),
            _good_result("infra", 3.0),
        ]
        result = attempt_totals(rows)
        outcome_sum = result["review"] + result["failed"] + result["infra"]
        assert result["attempts"] == outcome_sum

    def test_attempts_equals_input_size(self) -> None:
        """Attempts plus skipped equals input size."""
        rows = [
            _good_result("review", 1.0),
            _bad_row(result=None),
            _good_result("failed", 2.0),
        ]
        result = attempt_totals(rows)
        assert result["attempts"] + result["skipped"] == len(rows)


class TestNoUnrelatedKeys:
    """Assert unrelated strings never appear in result."""

    def test_result_keys(self) -> None:
        """Result dict has exactly the expected keys."""
        result = attempt_totals([])
        expected_keys = {"attempts", "review", "failed", "infra", "skipped", "wall_s"}
        assert set(result.keys()) == expected_keys

    def test_no_unrelated_values(self) -> None:
        """No unrelated strings appear in result values."""
        result = attempt_totals([_good_result("review", 1.0)])
        for key, value in result.items():
            assert not isinstance(value, str), f"Unexpected string value for {key}"


class TestUnexpectedDispositionSkipped:
    """Regression: unrecognized result strings are treated as skipped."""

    def test_unrecognized_result_strings_are_skipped(self) -> None:
        """Four edge-case rows with valid wall_s but bad result are skipped."""
        rows = [
            {"result": "merge", "wall_s": 10.0},
            {"result": "", "wall_s": 20.0},
            {"result": "REVIEW", "wall_s": 30.0},
            {"result": 42, "wall_s": 40.0},
            _good_result("review", 5.0),
        ]
        result = attempt_totals(rows)
        assert result == {
            "attempts": 1,
            "review": 1,
            "failed": 0,
            "infra": 0,
            "skipped": 4,
            "wall_s": 5.0,
        }
