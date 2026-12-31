"""Tests that each partial refill respects the live worker bound.

With workers=2 and four ordinary tasks, the first task blocks until two
shorter jobs complete on the other seat.  Claim/finish events are recorded
and replayed to assert no more than two are active at any time.
"""

import importlib.util
import threading
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def _make_tasks(q: Any, ordinary_ids: list[str]) -> None:
    """Write spec files for ordinary tasks and ingest them."""
    inbox = q.root / "inbox"
    for tid in ordinary_ids:
        spec = f"---\nid: {tid}\ndata_class: public\nminutes: 1\n---\n# {tid}\n"
        (inbox / f"{tid}.md").write_text(spec)
    q.ingest()


def _put(q: Any, task_id: str, state: str) -> None:
    """Change a task's state via queue.save."""
    q.save(q.load(task_id) | {"state": state}, "test")


def test_scheduler_limit_two_workers(tmp_path: Path) -> None:
    """With 2 workers and 4 tasks, at most 2 are active at any boundary.

    The first task blocks on an Event until two shorter tasks complete,
    exercising the partial-refill path while a long job remains active.
    """
    task_ids = [f"task-{i}" for i in range(4)]
    q = tq.Queue(tmp_path / "q")
    _make_tasks(q, task_ids)
    for tid in task_ids:
        _put(q, tid, "pending")

    events: list[tuple[float, str, str]] = []
    lock = threading.Lock()
    barrier = threading.Event()

    def runner(task: dict[str, Any], base: str, queue: Any) -> dict[str, Any]:
        mono = __import__("time").monotonic()
        with lock:
            events.append((mono, "claim", task["id"]))
        if task["id"] == "task-0":
            barrier.wait(timeout=10)
        return {"ok": True, "branch": "local/" + task["id"]}

    original_finish = q.finish

    def finish_track(task: dict[str, Any], outcome: dict[str, Any]) -> None:
        mono = __import__("time").monotonic()
        with lock:
            events.append((mono, "finish", task["id"]))
        original_finish(task, outcome)

    q.finish = finish_track

    with (
        __import__("unittest.mock").mock.patch(
            "time.monotonic", side_effect=__import__("itertools").count(1.0)
        ),
        __import__("unittest.mock").mock.patch("time.sleep", return_value=None),
    ):
        try:
            tq.supervise(q, workers=2, runner=runner, idle_poll_s=0.01)
        finally:
            barrier.set()

    events.sort()
    active_set: set[str] = set()
    max_active = 0
    for _ts, etype, tid in events:
        if etype == "claim":
            active_set.add(tid)
        else:
            active_set.discard(tid)
        max_active = max(max_active, len(active_set))

    assert max_active <= 2, f"Max concurrent tasks was {max_active}"
    assert len(task_ids) == 4
    claimed = [t for _ts, et, t in events if et == "claim"]
    finished = [t for _ts, et, t in events if et == "finish"]
    assert len(claimed) == 4
    assert len(finished) == 4
