"""Judge how one replayed item went."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import replay_report
import spec_check
import work_items

from .test_work_plan import CODE, REQUIREMENTS


def _make_task(
    state: str, attempts: int = 1, history: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """A task record with the given state and attempts."""
    return {"state": state, "attempts": attempts, "history": history or []}


def _make_folder(tmp_path: Path, id: str) -> Path:
    """Create an item folder with requirements and plan."""
    folder = tmp_path / id
    folder.mkdir()
    work_items.store_answer(folder, "requirements", REQUIREMENTS)
    work_items.store_answer(folder, "plan", {"version": 1, "slices": [CODE]})
    return folder


def _make_empty_folder(tmp_path: Path, id: str) -> Path:
    """Create an item folder without a plan."""
    folder = tmp_path / id
    folder.mkdir()
    work_items.store_answer(folder, "requirements", REQUIREMENTS)
    return folder


def _make_by_id(id: str) -> dict[str, dict[str, Any]]:
    """A by_id mapping with a plan task for the item."""
    return {f"{id}-plan": {"state": "running"}}


def _recorded_by_id(
    folder: Path, tasks: dict[str, str], by_id: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Add task records to by_id based on task names mapped to states."""
    for suffix, state in tasks.items():
        task_id = f"{folder.name}-{suffix}"
        by_id[task_id] = _make_task(state)
    return by_id


class TestOutcomeBasic:
    """Basic outcome tests for a replayed item."""

    def test_all_review_first_try(self, tmp_path: Path) -> None:
        """All four tasks review with attempts 1 gives Outcome(True, True, 4, 4)."""
        folder = _make_folder(tmp_path, "replay-1")
        by_id = _make_by_id("replay-1")
        _recorded_by_id(
            folder, {"1i": "review", "1t": "review", "1c": "review", "note": "review"}, by_id
        )
        result = replay_report.outcome(folder, by_id)
        assert result == replay_report.Outcome(True, True, 4, 4)

    def test_one_attempts_two(self, tmp_path: Path) -> None:
        """One task with attempts 2 gives Outcome(True, False, 3, 4)."""
        folder = _make_folder(tmp_path, "replay-1")
        by_id = _make_by_id("replay-1")
        _recorded_by_id(
            folder, {"1i": "review", "1t": "review", "1c": "review", "note": "review"}, by_id
        )
        by_id["replay-1-1t"]["attempts"] = 2
        result = replay_report.outcome(folder, by_id)
        assert result == replay_report.Outcome(True, False, 3, 4)

    def test_one_blocked_rest_pending(self, tmp_path: Path) -> None:
        """1i review, 1t blocked, rest pending gives Outcome(True, False, 1, 2)."""
        folder = _make_folder(tmp_path, "replay-1")
        by_id = _make_by_id("replay-1")
        _recorded_by_id(
            folder, {"1i": "review", "1t": "blocked", "1c": "pending", "note": "pending"}, by_id
        )
        result = replay_report.outcome(folder, by_id)
        assert result == replay_report.Outcome(True, False, 1, 2)

    def test_all_pending(self, tmp_path: Path) -> None:
        """All tasks pending gives None."""
        folder = _make_folder(tmp_path, "replay-1")
        by_id = _make_by_id("replay-1")
        _recorded_by_id(
            folder, {"1i": "pending", "1t": "pending", "1c": "pending", "note": "pending"}, by_id
        )
        result = replay_report.outcome(folder, by_id)
        assert result is None


class TestOutcomeNoPlan:
    """Outcome when the plan task has no ids from chain."""

    def test_plan_blocked(self, tmp_path: Path) -> None:
        """Plan blocked gives Outcome(False, False, 0, 0)."""
        folder = _make_empty_folder(tmp_path, "replay-1")
        by_id = {"replay-1-plan": {"state": "blocked"}}
        result = replay_report.outcome(folder, by_id)
        assert result == replay_report.Outcome(False, False, 0, 0)

    def test_plan_cancelled(self, tmp_path: Path) -> None:
        """Plan cancelled gives Outcome(False, False, 0, 0)."""
        folder = _make_empty_folder(tmp_path, "replay-1")
        by_id = {"replay-1-plan": {"state": "cancelled"}}
        result = replay_report.outcome(folder, by_id)
        assert result == replay_report.Outcome(False, False, 0, 0)

    def test_plan_running(self, tmp_path: Path) -> None:
        """Plan running gives None."""
        folder = _make_empty_folder(tmp_path, "replay-1")
        by_id = {"replay-1-plan": {"state": "running"}}
        result = replay_report.outcome(folder, by_id)
        assert result is None

    def test_plan_done(self, tmp_path: Path) -> None:
        """Plan done gives None."""
        folder = _make_empty_folder(tmp_path, "replay-1")
        by_id = {"replay-1-plan": {"state": "done"}}
        result = replay_report.outcome(folder, by_id)
        assert result is None

    def test_plan_no_record(self, tmp_path: Path) -> None:
        """Plan not in by_id gives None."""
        folder = _make_empty_folder(tmp_path, "replay-1")
        by_id: dict[str, dict[str, Any]] = {}
        result = replay_report.outcome(folder, by_id)
        assert result is None


class TestOutcomePlanValid:
    """Outcome with spec_check.problems replaced."""

    def test_bad_spec_check(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """spec_check.problems returning ['bad'] gives plan_valid=False."""
        folder = _make_folder(tmp_path, "replay-1")
        by_id = _make_by_id("replay-1")
        _recorded_by_id(
            folder, {"1i": "review", "1t": "review", "1c": "review", "note": "review"}, by_id
        )

        def fake_problems(spec: str, exists: Any) -> list[str]:
            """Always return problems."""
            return ["bad"]

        monkeypatch.setattr(spec_check, "problems", fake_problems)
        result = replay_report.outcome(folder, by_id)
        assert result is not None
        assert result.plan_valid is False
