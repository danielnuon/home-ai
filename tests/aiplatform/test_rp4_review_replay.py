"""Tests for run_review: scoring a solver on a review suite.

Covers normal scoring, call order, one attempt each, duplicate ids,
empty ids, and solver exception propagation.
"""

import importlib
import sys
from pathlib import Path

import pytest

from aiplatform.inference.selector.suites import Item, seeded_review

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
replay = importlib.import_module("replay")


class TestRunReviewNormal:
    """Normal scoring with seeded_review items."""

    def test_exact_suite_result(self) -> None:
        """Two items: one correct, one wrong line reported."""
        item_a = seeded_review("a", "diff a", frozenset([10]))
        item_b = seeded_review("b", "diff b", frozenset([20]))

        call_order: list[str] = []

        def solve(item: Item, attempt: int) -> str:
            call_order.append(item.id)
            if item.id == "a":
                return "line 10"
            return "line 99"

        result = replay.run_review([item_a, item_b], solve)

        assert call_order == ["a", "b"]
        assert result.score == pytest.approx(0.5)
        assert result.pass_at == {1: 0.5}

    def test_one_attempt_each(self) -> None:
        """Each item is solved exactly once (attempt 1 only)."""
        item = seeded_review("x", "diff x", frozenset([5]))

        attempts: list[int] = []

        def solve(item: Item, attempt: int) -> str:
            attempts.append(attempt)
            return "line 5"

        replay.run_review([item], solve)

        assert attempts == [0]


class TestRunReviewValidation:
    """Validation of items argument."""

    def test_empty_list_raises(self) -> None:
        """Empty items list raises ValueError."""
        with pytest.raises(ValueError, match="items must not be empty"):
            replay.run_review([], lambda item, n: "")

    def test_empty_id_raises(self) -> None:
        """Item with empty id raises ValueError."""
        item = Item("", "prompt", lambda o: 1.0)
        with pytest.raises(ValueError, match="item id must not be empty"):
            replay.run_review([item], lambda item, n: "")

    def test_duplicate_ids_raises(self) -> None:
        """Duplicate item ids raise ValueError."""
        item = Item("dup", "prompt", lambda o: 1.0)
        with pytest.raises(ValueError, match="item ids must be unique"):
            replay.run_review([item, item], lambda item, n: "")


class TestRunReviewException:
    """Solver exception propagation."""

    def test_solver_exception_propagates(self) -> None:
        """A solver exception is propagated unchanged."""

        def solve(item: Item, attempt: int) -> str:
            raise RuntimeError("boom")

        item = seeded_review("e", "diff e", frozenset([1]))
        with pytest.raises(RuntimeError, match="boom"):
            replay.run_review([item], solve)
