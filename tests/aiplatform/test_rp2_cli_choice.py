"""Tests for scripts/local-coder/replay.py choose_cli function."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))

import importlib

replay = importlib.import_module("replay")

TASKS = ["task-a", "task-b", "task-c", "task-d", "task-e"]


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


def _baseline(
    rows: list[dict[str, object]] | None = None,
) -> dict[str, dict[str, object]]:
    """Build a baseline mapping from a list of rows."""
    if rows is None:
        rows = [_row() for _ in TASKS]
    return {tid: row for tid, row in zip(TASKS, rows, strict=False)}


def _candidate(
    rows: list[dict[str, object]] | None = None,
) -> dict[str, dict[str, object]]:
    """Build a candidate mapping from a list of rows."""
    if rows is None:
        rows = [_row() for _ in TASKS]
    return {tid: row for tid, row in zip(TASKS, rows, strict=False)}


class TestChooseCliBasic:
    """Basic choose_cli behaviour."""

    def test_equal_fixes_equal_accepted_returns_mini(self) -> None:
        """+1 with equal fixes returns mini-swe-agent."""
        base = _baseline([_row() for _ in TASKS])
        cand = _candidate([_row() for _ in TASKS])
        assert replay.choose_cli(base, cand) == "mini-swe-agent"

    def test_candidate_more_fixes_returns_mini(self) -> None:
        """+1 with more fixes returns mini-swe-agent."""
        base = _baseline([_row() for _ in TASKS])
        cand_rows = [_row(review_fixes=2) for _ in TASKS]
        cand = _candidate(cand_rows)
        assert replay.choose_cli(base, cand) == "mini-swe-agent"

    def test_candidate_more_accepted_fewer_fixes_returns_opencode(self) -> None:
        """+2 with fewer fixes returns opencode."""
        base_rows = [_row(verdict="parked") for _ in TASKS]
        base = _baseline(base_rows)
        cand_rows = [_row() for _ in TASKS]
        cand = _candidate(cand_rows)
        assert replay.choose_cli(base, cand) == "opencode"

    def test_tie_accepted_returns_mini(self) -> None:
        """Tie in accepted returns mini-swe-agent."""
        base_rows = [_row() for _ in TASKS[:3]] + [_row(verdict="parked") for _ in TASKS[3:]]
        base = _baseline(base_rows)
        cand_rows = [_row() for _ in TASKS[:3]] + [_row(verdict="parked") for _ in TASKS[3:]]
        cand = _candidate(cand_rows)
        assert replay.choose_cli(base, cand) == "mini-swe-agent"


class TestChooseCliEdgeCases:
    """Edge cases for choose_cli."""

    def test_missing_id_raises(self) -> None:
        """Missing id in candidate raises ValueError."""
        base = _baseline()
        cand = _candidate()
        del cand["task-a"]
        with pytest.raises(ValueError, match="candidate must have exactly 5"):
            replay.choose_cli(base, cand)

    def test_wrong_number_of_tasks_raises(self) -> None:
        """Wrong number of tasks raises ValueError."""
        base = _baseline()
        cand = _candidate()
        cand["task-f"] = _row()
        with pytest.raises(ValueError, match="candidate must have exactly 5"):
            replay.choose_cli(base, cand)

    def test_reordering_same_ids_works(self) -> None:
        """Reordering keys with same ids works."""
        base = _baseline()
        cand_rows = [_row() for _ in TASKS]
        cand = {TASKS[i]: cand_rows[i] for i in reversed(range(len(TASKS)))}
        assert replay.choose_cli(base, cand) == "mini-swe-agent"

    def test_two_fixes_distinguishes_total(self) -> None:
        """One row with 2 fixes distinguishes total from fraction."""
        base_rows = [_row() for _ in TASKS]
        base = _baseline(base_rows)
        cand_rows = [_row() for _ in TASKS[:4]] + [_row(review_fixes=2)]
        cand = _candidate(cand_rows)
        # Same accepted count, candidate has more fixes -> mini
        assert replay.choose_cli(base, cand) == "mini-swe-agent"

    def test_different_id_sets_raises(self) -> None:
        """Different id sets raise ValueError."""
        base = _baseline()
        cand = _candidate()
        del cand["task-a"]
        cand["task-f"] = _row()
        with pytest.raises(ValueError, match="id sets must match"):
            replay.choose_cli(base, cand)

    def test_blank_id_rejected(self) -> None:
        """Blank ids on both sides raise ValueError."""
        base = _baseline()
        base[""] = _row()
        cand = _candidate()
        cand[""] = _row()
        with pytest.raises(ValueError, match="id must not be blank"):
            replay.choose_cli(base, cand)

    def test_blank_id_rejected_one_side(self) -> None:
        """Extra blank on one side raises ValueError."""
        base = _baseline()
        base[""] = _row()
        cand = _candidate()
        with pytest.raises(ValueError, match="id must not be blank"):
            replay.choose_cli(base, cand)

    def test_whitespace_key_rejected(self) -> None:
        """Whitespace-only key on both sides raises ValueError."""
        base = _baseline()
        del base["task-a"]
        base["   "] = _row()
        cand = _candidate()
        del cand["task-a"]
        cand["   "] = _row()
        with pytest.raises(ValueError, match="id must not be blank"):
            replay.choose_cli(base, cand)

    def test_invalid_score_row_raises(self) -> None:
        """Invalid score row on either side raises ValueError."""
        base = _baseline()
        base["task-a"] = {"verdict": "bad"}
        cand = _candidate()
        with pytest.raises(ValueError):
            replay.choose_cli(base, cand)


class TestChooseCliFiveTaskCrossover:
    """Five-task CLI crossover scenarios."""

    def test_four_approved_one_unmerged_baseline_gain_one(self) -> None:
        """Baseline 4 approved merged zero-fix + 1 unmerged; candidate 5 approved -> opencode."""
        base_rows = [_row() for _ in range(4)] + [_row(merged=False)]
        base = _baseline(base_rows)
        cand_rows = [_row() for _ in range(5)]
        cand = _candidate(cand_rows)
        assert replay.choose_cli(base, cand) == "opencode"

    def test_three_zero_fix_two_unmerged_baseline_gain_one_with_fix(self) -> None:
        """Baseline 3 zero-fix + 2 unmerged; candidate 4 zero-fix + 1 unmerged with fix -> mini."""
        base_rows = [_row() for _ in range(3)] + [_row(merged=False) for _ in range(2)]
        base = _baseline(base_rows)
        cand_rows = [_row() for _ in range(4)] + [_row(merged=False, review_fixes=1)]
        cand = _candidate(cand_rows)
        assert replay.choose_cli(base, cand) == "mini-swe-agent"

    def test_zero_minutes_valid(self) -> None:
        """Zero minutes is a valid value."""
        base_rows = [_row(minutes=0.0) for _ in TASKS]
        base = _baseline(base_rows)
        cand_rows = [_row(minutes=0.0) for _ in TASKS]
        cand = _candidate(cand_rows)
        assert replay.choose_cli(base, cand) == "mini-swe-agent"
