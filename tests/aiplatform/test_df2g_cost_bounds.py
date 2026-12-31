"""Tests for cost overflow and boundary validation in attempt_cost."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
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


class TestOverflow:
    """Overflow edge-case tests for attempt_cost."""

    def test_huge_prefill_ms(self) -> None:
        """10**400 for prefill_ms raises ValueError with clean message."""
        ids = ["t1"]
        rows = [_row("t1", 1, prefill_ms=10**400, decode_ms=0.0, wall_s=0.0)]
        with pytest.raises(ValueError, match="invalid attempt cost"):
            comparison_cost.attempt_cost(ids, rows)

    def test_huge_decode_ms(self) -> None:
        """10**400 for decode_ms raises ValueError with clean message."""
        ids = ["t1"]
        rows = [_row("t1", 1, prefill_ms=0.0, decode_ms=10**400, wall_s=0.0)]
        with pytest.raises(ValueError, match="invalid attempt cost"):
            comparison_cost.attempt_cost(ids, rows)

    def test_huge_wall_s(self) -> None:
        """10**400 for wall_s raises ValueError with clean message."""
        ids = ["t1"]
        rows = [_row("t1", 1, prefill_ms=0.0, decode_ms=0.0, wall_s=10**400)]
        with pytest.raises(ValueError, match="invalid attempt cost"):
            comparison_cost.attempt_cost(ids, rows)

    def test_two_rows_large_wall_s(self) -> None:
        """Two rows each with wall_s=1e308 raises ValueError."""
        ids = ["t1"]
        rows = [
            _row("t1", 1, prefill_ms=0.0, decode_ms=0.0, wall_s=1e308),
            _row("t1", 2, prefill_ms=0.0, decode_ms=0.0, wall_s=1e308),
        ]
        with pytest.raises(ValueError, match="invalid attempt cost"):
            comparison_cost.attempt_cost(ids, rows)


class TestDuplicateUnknownMissing:
    """Duplicate, unknown and missing task id tests for attempt_cost."""

    def test_duplicate_id(self) -> None:
        """Duplicate (id, attempt) pair raises ValueError with clean message."""
        ids = ["t1"]
        rows = [
            _row("t1", 1, prefill_ms=100, decode_ms=200, wall_s=1.0),
            _row("t1", 1, prefill_ms=300, decode_ms=400, wall_s=2.0),
        ]
        with pytest.raises(ValueError, match="invalid attempt cost"):
            comparison_cost.attempt_cost(ids, rows)

    def test_unknown_id(self) -> None:
        """Row referencing an unknown id raises ValueError with clean message."""
        ids = ["t1"]
        rows = [_row("t_unknown", 1, prefill_ms=100, decode_ms=200, wall_s=1.0)]
        with pytest.raises(ValueError, match="invalid attempt cost"):
            comparison_cost.attempt_cost(ids, rows)

    def test_missing_id(self) -> None:
        """Provided id with no rows raises ValueError with clean message."""
        ids = ["t1", "t2"]
        rows = [_row("t1", 1, prefill_ms=100, decode_ms=200, wall_s=1.0)]
        with pytest.raises(ValueError, match="invalid attempt cost"):
            comparison_cost.attempt_cost(ids, rows)


class TestCleanMessage:
    """Ensure private task ids do not leak into the public error message."""

    def test_no_private_id_in_message(self) -> None:
        """Public message must not contain any private task id."""
        ids = ["t1"]
        rows = [_row("t_unknown", 1, prefill_ms=100, decode_ms=200, wall_s=1.0)]
        with pytest.raises(ValueError) as exc_info:
            comparison_cost.attempt_cost(ids, rows)
        msg = str(exc_info.value)
        assert "t_unknown" not in msg
        assert msg == "invalid attempt cost"


class TestOneShotIterator:
    """One-shot iterator tests for attempt_cost."""

    def test_one_shot_mixed_attempts(self) -> None:
        """One-shot generator of normal mixed attempts reports correct costs."""
        ids = ["t1", "t2"]
        rows_iter = iter(
            [
                _row("t1", 1, prefill_ms=100, decode_ms=200, wall_s=0.5),
                _row("t1", 2, prefill_ms=300, decode_ms=700, wall_s=1.5),
                _row("t2", 1, prefill_ms=500, decode_ms=500, wall_s=1.0),
            ]
        )
        model, wall = comparison_cost.attempt_cost(ids, rows_iter)
        assert model == pytest.approx(2.3)
        assert wall == pytest.approx(3.0)
