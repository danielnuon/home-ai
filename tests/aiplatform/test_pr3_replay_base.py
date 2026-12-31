"""Tests for replay_items.start_ref integration in task_queue."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import task_queue as tq

OLD = "b" * 40
TASK_SPEC = "---\nid: replay-1-1i\ndata_class: public\n---\n# One\n"


def _write_replay_json(q: tq.Queue) -> None:
    """Write work/replay-1/replay.json with a valid base commit."""
    work_dir = q.root / "work" / "replay-1"
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "replay.json").write_text('{"version": 1, "base": "' + OLD + '"}')


def _make_queue(tmp_path: Path) -> tq.Queue:
    """Create an empty queue at tmp_path / 'q'."""
    q = tq.Queue(tmp_path / "q")
    return q


def test_base_for_replay_starts_from_old_commit(tmp_path: Path) -> None:
    """base_for the first task of replay-1 is OLD."""
    q = _make_queue(tmp_path)
    _write_replay_json(q)
    q.add_work("replay-1", "replay-1-1i", TASK_SPEC)
    assert q.base_for(q.tasks()[0]) == OLD


def test_base_for_missing_replay_json_is_unusable(tmp_path: Path) -> None:
    """Without replay.json, base_for is refs/replay/unusable, never origin/main."""
    q = _make_queue(tmp_path)
    work_dir = q.root / "work" / "replay-1"
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "replay.json").write_text("{")
    q.add_work("replay-1", "replay-1-1i", TASK_SPEC)
    task = q.tasks()[0]
    assert q.base_for(task) == "refs/replay/unusable"
    assert q.base_for(task) != "origin/main"


def test_base_for_non_replay_gives_origin_main(tmp_path: Path) -> None:
    """The same task for item idea-1 gives origin/main."""
    q = _make_queue(tmp_path)
    q.add_work("idea-1", "replay-1-1i", TASK_SPEC)
    assert q.base_for(q.tasks()[0]) == "origin/main"


def test_base_for_dependency_branch(tmp_path: Path) -> None:
    """A second task with depends_on gives the first task's branch."""
    q = _make_queue(tmp_path)
    _write_replay_json(q)
    q.add_work("replay-1", "replay-1-1i", TASK_SPEC)
    task1 = q.tasks()[0]
    # Save first task with state "review" and branch "local/replay-1-1i"
    task1.update(state="review", branch="local/replay-1-1i")
    q.save(task1, "reviewed", "branch set")
    # Add second task depending on the first
    spec2 = "---\nid: replay-1-2i\ndata_class: public\ndepends_on: [replay-1-1i]\n---\n# Two\n"
    q.add_work("replay-1", "replay-1-2i", spec2)
    task2 = q.tasks()[1]
    assert q.base_for(task2) == "refs/heads/local/replay-1-1i"


def test_plan_attempt_records_replay_ref(tmp_path: Path) -> None:
    """plan_attempt records OLD for a replay work item."""
    q = _make_queue(tmp_path)
    _write_replay_json(q)
    recorded: list[str] = []

    def fake_sh(cmd: list[str], log: Path, timeout: int = 600, cwd: Any = None) -> int:
        return 0

    def fake_run_agent(task: Any, base: str, log: Path, q: Any) -> tuple[Any, str]:
        recorded.append(base)
        return (None, "")

    original_sh = tq.sh
    original_run_agent = tq.run_agent
    tq.sh = fake_sh
    tq.run_agent = fake_run_agent
    try:
        with pytest.raises(tq.AttemptFailed):
            tq.plan_attempt(
                {"id": "x", "work_item": "replay-1", "work_step": "plan"},
                q,
                tmp_path / "log",
                {},
            )
        assert recorded == [OLD]
    finally:
        tq.sh = original_sh
        tq.run_agent = original_run_agent


def test_plan_attempt_unusable_ref_without_replay_json(tmp_path: Path) -> None:
    """Without replay.json the unusable ref is recorded."""
    q = _make_queue(tmp_path)
    work_dir = q.root / "work" / "replay-1"
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "replay.json").write_text("{")
    q.add_work("replay-1", "replay-1-1i", TASK_SPEC)
    recorded: list[str] = []

    def fake_sh(cmd: list[str], log: Path, timeout: int = 600, cwd: Any = None) -> int:
        return 0

    def fake_run_agent(task: Any, base: str, log: Path, q: Any) -> tuple[Any, str]:
        recorded.append(base)
        return (None, "")

    original_sh = tq.sh
    original_run_agent = tq.run_agent
    tq.sh = fake_sh
    tq.run_agent = fake_run_agent
    try:
        with pytest.raises(tq.AttemptFailed):
            tq.plan_attempt(
                {"id": "x", "work_item": "replay-1", "work_step": "plan"},
                q,
                tmp_path / "log",
                {},
            )
        assert recorded == ["refs/replay/unusable"]
    finally:
        tq.sh = original_sh
        tq.run_agent = original_run_agent


def test_plan_attempt_origin_main_for_idea(tmp_path: Path) -> None:
    """For idea-1 the origin/main ref is recorded."""
    q = _make_queue(tmp_path)
    recorded: list[str] = []

    def fake_sh(cmd: list[str], log: Path, timeout: int = 600, cwd: Any = None) -> int:
        return 0

    def fake_run_agent(task: Any, base: str, log: Path, q: Any) -> tuple[Any, str]:
        recorded.append(base)
        return (None, "")

    original_sh = tq.sh
    original_run_agent = tq.run_agent
    tq.sh = fake_sh
    tq.run_agent = fake_run_agent
    try:
        with pytest.raises(tq.AttemptFailed):
            tq.plan_attempt(
                {"id": "x", "work_item": "idea-1", "work_step": "plan"},
                q,
                tmp_path / "log",
                {},
            )
        assert recorded == ["origin/main"]
    finally:
        tq.sh = original_sh
        tq.run_agent = original_run_agent
