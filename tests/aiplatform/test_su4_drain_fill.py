"""Tests for drain-fill logic in task_queue (decision su4)."""

import datetime
import importlib.util
import itertools
import threading
from pathlib import Path
from typing import Any
from unittest.mock import patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def make(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with one task per keyword."""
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


def test_drain_budget_s_empty() -> None:
    """Empty running list returns 0.0."""
    now = datetime.datetime.now(datetime.UTC)
    assert tq.drain_budget_s([], now) == 0.0


def test_drain_budget_s_one_task_10_min_ago() -> None:
    """One task, minutes 40, started 10 min ago -> 1800.0."""
    now = datetime.datetime.now(datetime.UTC)
    started = now - datetime.timedelta(minutes=10)
    task = {"id": "a", "minutes": 40, "started": started.isoformat()}
    assert tq.drain_budget_s([task], now) == 1800.0


def test_drain_budget_s_two_tasks() -> None:
    """Two tasks -> max remaining is 1500.0."""
    now = datetime.datetime.now(datetime.UTC)
    t1 = {"id": "a", "minutes": 40, "started": (now - datetime.timedelta(minutes=30)).isoformat()}
    t2 = {"id": "b", "minutes": 30, "started": (now - datetime.timedelta(minutes=5)).isoformat()}
    assert tq.drain_budget_s([t1, t2], now) == 1500.0


def test_drain_budget_s_over_limit() -> None:
    """A task started 50 min ago with minutes 40 -> 0.0."""
    now = datetime.datetime.now(datetime.UTC)
    started = now - datetime.timedelta(minutes=50)
    task = {"id": "a", "minutes": 40, "started": started.isoformat()}
    assert tq.drain_budget_s([task], now) == 0.0


def test_drain_budget_s_missing_started() -> None:
    """Missing started -> its full limit."""
    now = datetime.datetime.now(datetime.UTC)
    task = {"id": "a", "minutes": 40}
    assert tq.drain_budget_s([task], now) == 2400.0


def test_drain_fill_budget_filter() -> None:
    """Budget 1500 s filters out tasks exceeding it."""
    now = datetime.datetime.now(datetime.UTC)
    # Running task: 30 min, started 5 min ago -> remaining = 1500
    running = [
        {"id": "x", "minutes": 30, "started": (now - datetime.timedelta(minutes=5)).isoformat()},
    ]
    t20 = {"id": "a", "minutes": 20}
    t25 = {"id": "b", "minutes": 25}
    t30 = {"id": "c", "minutes": 30}
    result = tq.drain_fill([t20, t25, t30], running, free=3, now=now)
    ids = {t["id"] for t in result}
    assert ids == {"a", "b"}


def test_drain_fill_free_0() -> None:
    """Free 0 -> []."""
    now = datetime.datetime.now(datetime.UTC)
    t = {"id": "a", "minutes": 20}
    result = tq.drain_fill([t], [], free=0, now=now)
    assert result == []


def test_drain_fill_no_running() -> None:
    """No running tasks -> []."""
    now = datetime.datetime.now(datetime.UTC)
    t = {"id": "a", "minutes": 20}
    result = tq.drain_fill([t], [], free=3, now=now)
    assert result == []


def test_supervise_drain_claims_short(tmp_path: Path) -> None:
    """Short task claimed during drain, long task not."""
    q = make(
        tmp_path,
        a="priority: 10\nminutes: 40\n",
        b="priority: 10\nminutes: 1\n",
        c="priority: 10\nminutes: 50\n",
    )
    set_state(
        q,
        "a",
        "running",
        started=datetime.datetime.now(datetime.UTC).isoformat(),
    )
    set_state(q, "b", "pending")
    set_state(q, "c", "pending")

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
        # workers=2 so free=1 when task a is running
        tq.supervise(q, workers=2, runner=fake_runner, update_check=fake_update_check)

    assert "a" in runner_calls
    assert "b" in runner_calls
    assert "c" not in runner_calls
    assert (q.root / "control" / "supervisor.restart").exists()


def test_default_minutes_is_30() -> None:
    """A task without ``minutes`` counts as 30 minutes, running or ready."""
    now = datetime.datetime.now(datetime.UTC)
    assert tq.drain_budget_s([{"id": "x"}], now) == 1800.0
    kept = tq.drain_fill([{"id": "b"}], [{"id": "x"}], free=1, now=now)
    assert [t["id"] for t in kept] == ["b"]
    one_second_used = (now - datetime.timedelta(seconds=1)).isoformat()
    running = [{"id": "x", "minutes": 30, "started": one_second_used}]
    assert tq.drain_fill([{"id": "b"}], running, free=1, now=now) == []


def test_supervise_drain_respects_free_slots(tmp_path: Path) -> None:
    """While draining, no more tasks run at once than ``workers``."""
    q = make(
        tmp_path,
        a="priority: 1\nminutes: 40\n",
        b="priority: 10\nminutes: 1\n",
        d="priority: 10\nminutes: 1\n",
        e="priority: 10\nminutes: 1\n",
    )
    peak = 0
    checks = itertools.count()
    long_done = threading.Event()

    def fake_runner(task: Any, base: str, queue: Any) -> Any:
        nonlocal peak
        busy = sum(1 for i in "abde" if queue.load(i)["state"] == "running")
        peak = max(peak, busy)
        if task["id"] == "a":
            long_done.wait(2)
        elif task["id"] != "b":
            long_done.set()
        return {"ok": True, "branch": "local/test"}

    with (
        patch("time.monotonic", side_effect=itertools.count(1.0)),
        patch("time.sleep", return_value=None),
        patch.object(tq, "UPDATE_CHECK_S", 0),
    ):
        tq.supervise(
            q,
            workers=2,
            runner=fake_runner,
            update_check=lambda: "abc123def456" if next(checks) >= 1 else None,
        )

    assert peak == 2
