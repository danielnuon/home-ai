"""Offline tests for slice_times: per-slice aggregation across multiple slices."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))

import importlib

import pytest

comparison_cost = importlib.import_module("comparison_cost")


def _row(task_id: str, attempt: int, prefill_ms: float, decode_ms: float, wall_s: float) -> dict:
    """Build a single attempt row."""
    return {
        "id": task_id,
        "attempt": attempt,
        "prefill_ms": prefill_ms,
        "decode_ms": decode_ms,
        "wall_s": wall_s,
    }


class TestSliceTimesBasic:
    """Basic functionality: two slices, multiple tasks, mixed retries."""

    def test_two_slices_with_mixed_retries(self) -> None:
        """Two slices each with success and failed retries return correct sums."""
        groups = {
            "slice_a": ["task_a1", "task_a2"],
            "slice_b": ["task_b1", "task_b2"],
        }
        rows = [
            # slice_a: task_a1 attempt 1 (success)
            _row("task_a1", 1, 100, 200, 5.0),
            # slice_a: task_a1 attempt 2 (retry, failed)
            _row("task_a1", 2, 150, 250, 6.0),
            # slice_a: task_a2 attempt 1 (success)
            _row("task_a2", 1, 200, 300, 10.0),
            # slice_b: task_b1 attempt 1 (success)
            _row("task_b1", 1, 50, 100, 3.0),
            # slice_b: task_b2 attempt 1 (success)
            _row("task_b2", 1, 60, 120, 4.0),
        ]
        result = comparison_cost.slice_times(groups, rows)
        assert result["slice_a"] == pytest.approx((1.2, 21.0))
        assert result["slice_b"] == pytest.approx((0.33, 7.0))


class TestSliceTimesGenerator:
    """Test with generator input."""

    def test_generator_rows(self) -> None:
        """Generator rows are consumed once and produce correct results."""
        groups = {"slice_x": ["tx1"]}

        def gen() -> None:
            yield _row("tx1", 1, 1000, 2000, 10.0)
            yield _row("tx1", 2, 500, 500, 5.0)

        result = comparison_cost.slice_times(groups, gen())
        assert result["slice_x"] == pytest.approx((4.0, 15.0))


class TestSliceTimesOutOfWorkOrder:
    """Test with out-of-order rows."""

    def test_out_of_order_rows(self) -> None:
        """Rows in arbitrary order produce the same sums."""
        groups = {"s1": ["t1", "t2"]}
        rows = [
            _row("t2", 1, 100, 200, 5.0),
            _row("t1", 1, 300, 400, 10.0),
            _row("t1", 2, 50, 50, 2.0),
        ]
        result = comparison_cost.slice_times(groups, rows)
        assert result["s1"] == pytest.approx((1.1, 17.0))


class TestSliceTimesUnrelatedId:
    """Test that unrelated ids are skipped."""

    def test_unrelated_id_skipped(self) -> None:
        """Rows with ids not in any slice are ignored."""
        groups = {"s1": ["t1"]}
        rows = [
            _row("t1", 1, 100, 200, 5.0),
            _row("unrelated", 1, 999, 999, 99.0),
        ]
        result = comparison_cost.slice_times(groups, rows)
        assert result["s1"] == pytest.approx((0.3, 5.0))


class TestSliceTimesDuplicateAttribution:
    """Test duplicate task id across two groups."""

    def test_duplicate_task_across_groups(self) -> None:
        """Duplicate task id across groups raises ValueError."""
        groups = {
            "s1": ["t1"],
            "s2": ["t1"],
        }
        rows = [_row("t1", 1, 100, 200, 5.0)]
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, rows)


class TestSliceTimesDuplicateAttempts:
    """Test duplicate attempts for same task."""

    def test_duplicate_attempts(self) -> None:
        """Same (id, attempt) pair raises ValueError."""
        groups = {"s1": ["t1"]}
        rows = [
            _row("t1", 1, 100, 200, 5.0),
            _row("t1", 1, 300, 400, 10.0),
        ]
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, rows)


class TestSliceTimesMissingRows:
    """Test missing rows for a task id."""

    def test_missing_rows_for_task(self) -> None:
        """Missing rows for a task id raises ValueError."""
        groups = {"s1": ["t1", "t2"]}
        rows = [_row("t1", 1, 100, 200, 5.0)]
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, rows)


class TestSliceTimesMalformedRow:
    """Test malformed row handling."""

    def test_malformed_row_missing_field(self) -> None:
        """Row missing a required field raises ValueError."""
        groups = {"s1": ["t1"]}
        rows = [{"id": "t1", "attempt": 1}]
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, rows)

    def test_malformed_row_not_mapping(self) -> None:
        """Non-mapping row raises ValueError."""
        groups = {"s1": ["t1"]}
        rows = ["not a mapping"]
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, rows)

    def test_malformed_row_blank_id(self) -> None:
        """Row with blank id raises ValueError."""
        groups = {"s1": ["t1"]}
        rows = [
            _row("t1", 1, 100, 200, 5.0),
            {"id": "", "attempt": 1, "prefill_ms": 0, "decode_ms": 0, "wall_s": 0},
        ]
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, rows)

    def test_malformed_row_non_string_id(self) -> None:
        """Row with non-string id raises ValueError."""
        groups = {"s1": ["t1"]}
        rows = [{"id": 123, "attempt": 1, "prefill_ms": 0, "decode_ms": 0, "wall_s": 0}]
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, rows)


class TestSliceTimesInvalidGroups:
    """Test invalid groups input."""

    def test_empty_groups(self) -> None:
        """Empty groups mapping raises ValueError."""
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times({}, [])

    def test_non_mapping_groups(self) -> None:
        """Non-mapping groups raises ValueError."""
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times([], [])

    def test_blank_slice_id(self) -> None:
        """Blank slice id raises ValueError."""
        groups = {"": ["t1"]}
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, [])

    def test_non_string_slice_id(self) -> None:
        """Non-string slice id raises ValueError."""
        groups = {123: ["t1"]}
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, [])

    def test_empty_task_collection(self) -> None:
        """Empty task collection for a slice raises ValueError."""
        groups = {"s1": []}
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, [])

    def test_duplicate_task_in_same_group(self) -> None:
        """Duplicate task id within same group raises ValueError."""
        groups = {"s1": ["t1", "t1"]}
        with pytest.raises(ValueError, match="invalid slice costs"):
            comparison_cost.slice_times(groups, [])


class TestSliceTimesExactSums:
    """Test exact computed sums."""

    def test_exact_sums(self) -> None:
        """Sums are exact for simple integer inputs."""
        groups = {"s": ["t1", "t2"]}
        rows = [
            _row("t1", 1, 1000, 0, 10.0),
            _row("t2", 1, 0, 2000, 20.0),
        ]
        result = comparison_cost.slice_times(groups, rows)
        assert result["s"] == pytest.approx((3.0, 30.0))
