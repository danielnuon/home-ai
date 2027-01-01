"""Offline tests for comparison_report.measured."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
comparison_report = importlib.import_module("comparison_report")

_ERR = "incomplete comparison evidence"


def _make_row(
    task_id: str,
    attempt: int,
    prefill_ms: float = 100.0,
    decode_ms: float = 200.0,
    wall_s: float = 0.5,
) -> dict[str, object]:
    """Return a valid attempt row."""
    return {
        "id": task_id,
        "attempt": attempt,
        "prefill_ms": prefill_ms,
        "decode_ms": decode_ms,
        "wall_s": wall_s,
    }


def _make_groups_20() -> dict[str, list[str]]:
    """Return 20 groups each with one task."""
    groups: dict[str, list[str]] = {}
    for i in range(20):
        groups[f"slice-{i:02d}"] = [f"task-{i:02d}"]
    return groups


def _make_attempts_20() -> dict[str, int]:
    """Return attempts mapping all 20 tasks to count 1."""
    return {f"task-{i:02d}": 1 for i in range(20)}


class TestMeasuredHappyPath:
    """Valid twenty-group inputs succeed."""

    def test_twenty_groups_one_task_each(self) -> None:
        """Twenty groups, one task each, one attempt each."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        result = comparison_report.measured(groups, attempts, rows)
        assert len(result) == 20
        for sid in result:
            model_s, wall_s = result[sid]
            assert model_s == pytest.approx(0.3)
            assert wall_s == pytest.approx(0.5)

    def test_one_group_two_tasks(self) -> None:
        """Twenty groups, one with two tasks, rest with one."""
        groups: dict[str, list[str]] = {}
        groups["slice-00"] = ["task-00", "task-01"]
        for i in range(1, 20):
            groups[f"slice-{i:02d}"] = [f"task-{i + 1:02d}"]
        attempts = {f"task-{i:02d}": 1 for i in range(21)}
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(21)]
        result = comparison_report.measured(groups, attempts, rows)
        assert len(result) == 20
        model_s, wall_s = result["slice-00"]
        assert model_s == pytest.approx(0.6)
        assert wall_s == pytest.approx(1.0)

    def test_failed_first_try_accepted_second(self) -> None:
        """First try fails, second succeeds; both counted."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        attempts["task-00"] = 2
        rows = [
            _make_row("task-00", 1, prefill_ms=50.0, decode_ms=50.0, wall_s=0.3),
            _make_row("task-00", 2, prefill_ms=100.0, decode_ms=200.0, wall_s=0.5),
        ]
        for i in range(1, 20):
            rows.append(_make_row(f"task-{i:02d}", 1))
        result = comparison_report.measured(groups, attempts, rows)
        assert len(result) == 20
        model_s, wall_s = result["slice-00"]
        assert model_s == pytest.approx(0.4)
        assert wall_s == pytest.approx(0.8)


class TestMeasuredGeneratorShuffled:
    """Generator input in shuffled order with extra unrelated rows."""

    def test_generator_shuffled_extra_rows(self) -> None:
        """Generator shuffled with unrelated rows skipped."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        rows.append(
            {
                "id": "unrelated",
                "attempt": 1,
                "prefill_ms": 100.0,
                "decode_ms": 200.0,
                "wall_s": 0.5,
            }
        )
        rows.append(
            {
                "id": "also-unrelated",
                "attempt": 1,
                "prefill_ms": 100.0,
                "decode_ms": 200.0,
                "wall_s": 0.5,
            }
        )
        import random

        random.seed(42)
        random.shuffle(rows)
        result = comparison_report.measured(groups, attempts, iter(rows))
        assert len(result) == 20


class TestMeasuredValidationFailures:
    """Invalid inputs must raise ValueError without leaking a marker."""

    def test_wrong_group_count_19(self) -> None:
        """Nineteen groups instead of twenty raises."""
        groups = {f"slice-{i:02d}": [f"task-{i:02d}"] for i in range(19)}
        attempts = {f"task-{i:02d}": 1 for i in range(19)}
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(19)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_missing_first_task(self) -> None:
        """Missing a row for task-00 raises."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(1, 20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_gap_in_attempts(self) -> None:
        """Attempt 3 without 2 raises."""
        groups = _make_groups_20()
        attempts = {f"task-{i:02d}": 2 for i in range(20)}
        rows = []
        for i in range(20):
            rows.append(_make_row(f"task-{i:02d}", 1))
            rows.append(_make_row(f"task-{i:02d}", 3))
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_dropped_last_attempt(self) -> None:
        """Dropping one attempt from a full set raises."""
        groups = _make_groups_20()
        attempts = {f"task-{i:02d}": 2 for i in range(20)}
        rows = []
        for i in range(20):
            rows.append(_make_row(f"task-{i:02d}", 1))
            rows.append(_make_row(f"task-{i:02d}", 2))
        rows.pop()
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_repeated_pair(self) -> None:
        """Duplicate (id, attempt) raises."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        rows = [_make_row("task-00", 1) for _ in range(2)]
        rows += [_make_row(f"task-{i:02d}", 1) for i in range(1, 20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_absent_task_in_groups(self) -> None:
        """Task in groups but not in attempts raises."""
        groups = _make_groups_20()
        groups["slice-00"] = ["task-00", "task-99"]
        del groups["slice-01"]
        attempts = {f"task-{i:02d}": 1 for i in range(20)}
        attempts["task-99"] = 1
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_mismatched_expected_id(self) -> None:
        """Attempts count 2 but only one row raises."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        attempts["task-00"] = 2
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_very_large_count(self) -> None:
        """Very large count with few rows raises."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        attempts["task-00"] = 10**9
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_bool_count(self) -> None:
        """Bool attempt count raises."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        attempts["task-00"] = True
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_invalid_metrics(self) -> None:
        """Non-numeric prefill_ms raises."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        rows = [
            {
                "id": "task-00",
                "attempt": 1,
                "prefill_ms": "bad",
                "decode_ms": 200.0,
                "wall_s": 0.5,
            }
        ]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_task_in_both_groups(self) -> None:
        """Duplicate task across groups raises."""
        groups = _make_groups_20()
        groups["slice-00"] = ["task-00", "task-01"]
        groups["slice-01"] = ["task-01"]
        del groups["slice-02"]
        attempts = {f"task-{i:02d}": 1 for i in range(20)}
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_missing_id_in_row(self) -> None:
        """Row without id raises."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        rows = [
            {
                "attempt": 1,
                "prefill_ms": 100.0,
                "decode_ms": 200.0,
                "wall_s": 0.5,
            }
        ]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_non_string_id_in_row(self) -> None:
        """Row with non-string id raises."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        rows = [
            {
                "id": 123,
                "attempt": 1,
                "prefill_ms": 100.0,
                "decode_ms": 200.0,
                "wall_s": 0.5,
            }
        ]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_bool_attempt_in_row(self) -> None:
        """Bool attempt value in row raises."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        rows = [_make_row("task-00", True)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_non_string_group_key(self) -> None:
        """Non-string group key raises."""
        groups: dict[object, list[str]] = {0: [f"task-{j:02d}" for j in range(20)]}
        attempts = {f"task-{i:02d}": 1 for i in range(20)}
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_empty_group_value(self) -> None:
        """Empty group value raises."""
        groups = _make_groups_20()
        groups["slice-00"] = []
        attempts = _make_attempts_20()
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)

    def test_string_group_value(self) -> None:
        """String group value (bare string) raises."""
        groups = _make_groups_20()
        groups["slice-00"] = "task-00"
        attempts = _make_attempts_20()
        rows = [_make_row(f"task-{i:02d}", 1) for i in range(20)]
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.measured(groups, attempts, rows)
