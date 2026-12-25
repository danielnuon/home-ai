"""Tests for queue worker number assignment (decision 264)."""

import importlib.util
import threading
from pathlib import Path
from typing import Any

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


def test_two_tasks_get_workers_1_and_2(tmp_path: Path) -> None:
    """Two tasks running at once get 1 and 2 via supervise with 2 workers."""
    q = make(tmp_path, a="", b="")

    def recording_runner(task, base, q):
        return {"ok": True, "branch": f"local/{task['id']}", "note": "checks passed"}

    tq.supervise(q, 2, recording_runner, idle_poll_s=0.01)

    task_a = q.load("a")
    task_b = q.load("b")
    assert task_a["worker"] in (1, 2)
    assert task_b["worker"] in (1, 2)
    assert task_a["worker"] != task_b["worker"]


def test_worker_1_ends_next_gets_1(tmp_path: Path) -> None:
    """Worker 1's task ends while worker 2's still runs: the next task gets 1."""
    block_b = threading.Event()

    def recording_runner(task, base, q):
        if task["id"] == "b":
            block_b.wait(timeout=5)
        return {"ok": True, "branch": f"local/{task['id']}", "note": "checks passed"}

    # a and b start simultaneously (a=worker1, b=worker2), a finishes first, c gets worker 1
    q = make(tmp_path, a="", b="", c="")
    tq.supervise(q, 2, recording_runner, idle_poll_s=0.01)

    task_a = q.load("a")
    task_b = q.load("b")
    task_c = q.load("c")
    # a finishes first; a gets worker 1, b gets worker 2, c gets worker 1
    assert task_a["worker"] == 1
    assert task_b["worker"] == 2
    assert task_c["worker"] == 1


def test_worker_2_ends_first_next_gets_2(tmp_path: Path) -> None:
    """Worker 2's task ends first: the next task gets 2."""
    block_a = threading.Event()

    def recording_runner(task, base, q):
        if task["id"] == "a":
            block_a.wait(timeout=5)
        return {"ok": True, "branch": f"local/{task['id']}", "note": "checks passed"}

    # a and b start simultaneously (a=worker1, b=worker2), b finishes first, c gets worker 2
    q = make(tmp_path, a="", b="", c="")
    tq.supervise(q, 2, recording_runner, idle_poll_s=0.01)

    task_a = q.load("a")
    task_b = q.load("b")
    task_c = q.load("c")
    # b finishes first; a gets worker 1, b gets worker 2, c gets worker 2
    assert task_a["worker"] == 1
    assert task_b["worker"] == 2
    assert task_c["worker"] == 2


def test_one_worker_three_tasks_all_get_1(tmp_path: Path) -> None:
    """With one worker, three tasks in turn all get 1."""
    q = make(tmp_path, a="", b="", c="")

    def recording_runner(task, base, q):
        return {"ok": True, "branch": f"local/{task['id']}", "note": "checks passed"}

    tq.supervise(q, 1, recording_runner, idle_poll_s=0.01)

    task_a = q.load("a")
    task_b = q.load("b")
    task_c = q.load("c")
    assert task_a["worker"] == 1
    assert task_b["worker"] == 1
    assert task_c["worker"] == 1


def test_export_gives_number_while_running(tmp_path: Path) -> None:
    """The export gives the number while running."""
    q = make(tmp_path, a="")
    task = q.load("a")
    claimed = q.claim(task, 1)
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] == 1


def test_export_gives_none_in_review(tmp_path: Path) -> None:
    """The export gives None once the task is in review."""
    q = make(tmp_path, a="")
    task = q.load("a")
    claimed = q.claim(task, 1)
    claimed["state"] = "review"
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None


def test_export_gives_none_no_worker_key(tmp_path: Path) -> None:
    """The export gives None for a running task whose file has no worker."""
    q = make(tmp_path, a="")
    task = q.load("a")
    claimed = q.claim(task)  # no worker passed
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None


def test_export_gives_none_worker_true(tmp_path: Path) -> None:
    """The export gives None for a running task whose worker is True."""
    q = make(tmp_path, a="")
    task = q.load("a")
    claimed = q.claim(task, 1)
    claimed["worker"] = True
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None


def test_export_gives_none_worker_zero(tmp_path: Path) -> None:
    """The export gives None for a running task whose worker is 0."""
    q = make(tmp_path, a="")
    task = q.load("a")
    claimed = q.claim(task, 1)
    claimed["worker"] = 0
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None


def test_export_gives_none_worker_string(tmp_path: Path) -> None:
    """The export gives None for a running task whose worker is '2'."""
    q = make(tmp_path, a="")
    task = q.load("a")
    claimed = q.claim(task, 1)
    claimed["worker"] = "2"
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None
