"""Tests for ``scripts/local-coder/comparison_cost.attempt_cost``."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
comparison_cost = __import__("importlib").import_module("comparison_cost")


def _row(
    id: str,  # noqa: A002
    attempt: int,
    prefill_ms: float = 0.0,
    decode_ms: float = 0.0,
    wall_s: float = 0.0,
) -> dict[str, object]:
    """Build a minimal attempt row."""
    return {
        "id": id,
        "attempt": attempt,
        "prefill_ms": prefill_ms,
        "decode_ms": decode_ms,
        "wall_s": wall_s,
    }


class TestBasic:
    """Happy-path and edge-case tests for attempt_cost."""

    def test_one_task_one_attempt(self) -> None:
        """A single attempt returns correct model and wall seconds."""
        ids = ["slice-1"]
        rows = [_row("slice-1", 1, prefill_ms=500, decode_ms=1500, wall_s=2.0)]
        model, wall = comparison_cost.attempt_cost(ids, rows)
        assert model == pytest.approx(2.0)
        assert wall == pytest.approx(2.0)

    def test_two_tasks_failed_first(self) -> None:
        """Two tasks including a failed first try, summed correctly."""
        ids = ["t1", "t2"]
        rows = [
            _row("t1", 1, prefill_ms=100, decode_ms=200, wall_s=0.5),
            _row("t1", 2, prefill_ms=300, decode_ms=700, wall_s=1.5),
            _row("t2", 1, prefill_ms=500, decode_ms=500, wall_s=1.0),
        ]
        model, wall = comparison_cost.attempt_cost(ids, rows)
        assert model == pytest.approx(2.3)
        assert wall == pytest.approx(3.0)

    def test_one_shot_iterator(self) -> None:
        """Works with a one-shot generator (iterator consumed once)."""
        ids = ["x"]
        rows_iter = iter([_row("x", 1, prefill_ms=0, decode_ms=0, wall_s=0)])
        model, wall = comparison_cost.attempt_cost(ids, rows_iter)
        assert model == pytest.approx(0.0)
        assert wall == pytest.approx(0.0)

    def test_true_zero(self) -> None:
        """All-zero costs return zero model and wall seconds."""
        ids = ["z"]
        rows = [_row("z", 1, prefill_ms=0, decode_ms=0, wall_s=0)]
        model, wall = comparison_cost.attempt_cost(ids, rows)
        assert model == 0.0
        assert wall == 0.0

    def test_extra_fields_ignored(self) -> None:
        """Extra row fields are irrelevant."""
        ids = ["a"]
        rows = [_row("a", 1, prefill_ms=100, decode_ms=100, wall_s=0.2)]
        rows[0]["extra"] = "ignored"
        model, wall = comparison_cost.attempt_cost(ids, rows)
        assert model == pytest.approx(0.2)
        assert wall == pytest.approx(0.2)


class TestValidation:
    """Validation and error-path tests."""

    def test_empty_ids(self) -> None:
        """Empty ids collection raises ValueError."""
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost([], [_row("x", 1)])

    def test_bare_string_ids(self) -> None:
        """A bare string for ids raises ValueError."""
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost("x", [_row("x", 1)])

    def test_duplicate_ids(self) -> None:
        """Duplicate IDs raise ValueError."""
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(["x", "x"], [_row("x", 1)])

    def test_blank_id(self) -> None:
        """Blank string in ids raises ValueError."""
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost([" ", "y"], [_row("y", 1)])

    def test_missing_row_field(self) -> None:
        """Missing required row field raises ValueError."""
        ids = ["a"]
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [{"id": "a"}])

    def test_attempt_is_bool(self) -> None:
        """Boolean attempt raises ValueError."""
        ids = ["a"]
        row = _row("a", 1)
        row["attempt"] = True
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [row])

    def test_attempt_lt_one(self) -> None:
        """Attempt less than 1 raises ValueError."""
        ids = ["a"]
        row = _row("a", 0)
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [row])

    def test_nonfinite_prefill(self) -> None:
        """Non-finite prefill_ms raises ValueError."""
        ids = ["a"]
        row = _row("a", 1, prefill_ms=float("inf"))
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [row])

    def test_nonfinite_decode(self) -> None:
        """Non-finite decode_ms raises ValueError."""
        ids = ["a"]
        row = _row("a", 1, decode_ms=float("nan"))
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [row])

    def test_nonfinite_wall(self) -> None:
        """Non-finite wall_s raises ValueError."""
        ids = ["a"]
        row = _row("a", 1, wall_s=float("inf"))
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [row])

    def test_outsider_row_id(self) -> None:
        """Row with unknown id raises ValueError."""
        ids = ["a"]
        row = _row("b", 1)
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [row])

    def test_duplicate_attempt_pair(self) -> None:
        """Duplicate (id, attempt) raises ValueError."""
        ids = ["a"]
        rows = [_row("a", 1), _row("a", 1)]
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, rows)

    def test_missing_id_in_rows(self) -> None:
        """Not all ids have at least one row raises ValueError."""
        ids = ["a", "b"]
        rows = [_row("a", 1)]
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, rows)

    def test_huge_ints(self) -> None:
        """Very large integer values are handled correctly."""
        ids = ["h"]
        row = _row("h", 1, prefill_ms=10**18, decode_ms=10**18, wall_s=10**18)
        model, wall = comparison_cost.attempt_cost(ids, [row])
        assert model == pytest.approx(2 * 10**15)
        assert wall == pytest.approx(10**18)

    def test_negative_prefill(self) -> None:
        """Negative prefill_ms raises ValueError."""
        ids = ["a"]
        row = _row("a", 1, prefill_ms=-1)
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [row])

    def test_negative_wall(self) -> None:
        """Negative wall_s raises ValueError."""
        ids = ["a"]
        row = _row("a", 1, wall_s=-0.1)
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [row])

    def test_bool_prefill(self) -> None:
        """Boolean prefill_ms raises ValueError."""
        ids = ["a"]
        row = _row("a", 1, prefill_ms=True)
        with pytest.raises(ValueError):
            comparison_cost.attempt_cost(ids, [row])
