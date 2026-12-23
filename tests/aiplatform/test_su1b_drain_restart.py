"""Tests for drain-and-restart wiring in supervise (decision 230)."""

import importlib.util
from pathlib import Path
from typing import Any
from unittest.mock import patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def make(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with one task per keyword (id -> extra front matter lines)."""
    q = tq.Queue(tmp_path / "q")
    for task_id, extra in specs.items():
        text = f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# Task {task_id}\n"
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def set_state(q: Any, task_id: str, state: str, **fields: Any) -> None:
    """Set a task's state and any other fields, and save it."""
    task = q.load(task_id)
    task.update(state=state, **fields)
    q.save(task, "test")


def test_draining_stops_new_claims(tmp_path: Path) -> None:
    """A runner whose first task is still running when update_check returns a sha."""
    q = make(tmp_path, a="priority: 10\n", b="priority: 10\n")
    call_count = 0

    def fake_update_check() -> str | None:
        nonlocal call_count
        call_count += 1
        if call_count >= 2:
            return "abc123def456"
        return None

    runner_calls: list[str] = []

    def fake_runner(task: Any, base: str, queue: Any) -> Any:
        runner_calls.append(task["id"])
        return {"ok": True, "branch": "local/test"}

    with (
        patch("time.monotonic", side_effect=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]),
        patch("time.sleep", return_value=None),
        patch.object(tq, "UPDATE_CHECK_S", 0),
    ):
        tq.supervise(q, workers=1, runner=fake_runner, update_check=fake_update_check)

    assert runner_calls == ["a"]
    assert (q.root / "control" / "supervisor.restart").exists()


def test_no_drain_when_update_check_none(tmp_path: Path) -> None:
    """With update_check returning None, supervise runs ready tasks and writes no restart."""
    q = make(tmp_path, a="priority: 10\n", b="priority: 10\n")
    call_count = 0

    def fake_update_check() -> str | None:
        nonlocal call_count
        call_count += 1
        return None

    runner_calls: list[str] = []

    def fake_runner(task: Any, base: str, queue: Any) -> Any:
        runner_calls.append(task["id"])
        return {"ok": True, "branch": "local/test"}

    with (
        patch("time.monotonic", side_effect=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]),
        patch("time.sleep", return_value=None),
        patch.object(tq, "UPDATE_CHECK_S", 0),
    ):
        tq.supervise(q, workers=2, runner=fake_runner, update_check=fake_update_check)

    assert sorted(runner_calls) == ["a", "b"]
    assert not (q.root / "control" / "supervisor.restart").exists()
