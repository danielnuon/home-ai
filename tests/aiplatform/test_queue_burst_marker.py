"""Tests for the burst marker in task queue new_task and ingest round-trip."""

import importlib.util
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
        text = f"---\nid: {task_id}\ndata_class: public\n{extra}\n---\n# Task {task_id}\n"
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def test_new_task_burst_allowed():
    """burst=allowed in meta produces burst='allowed' in the task."""
    meta: dict[str, Any] = {"id": "t1", "burst": "allowed"}
    task = tq.new_task("t1", meta, None)
    assert task["burst"] == "allowed"


def test_new_task_burst_missing():
    """Missing burst key does not produce burst='allowed'."""
    meta: dict[str, Any] = {"id": "t2"}
    task = tq.new_task("t2", meta, None)
    assert task.get("burst") != "allowed"


def test_new_task_burst_true():
    """burst=True (boolean) does not produce burst='allowed'."""
    meta: dict[str, Any] = {"id": "t3", "burst": True}
    task = tq.new_task("t3", meta, None)
    assert task.get("burst") != "allowed"


def test_new_task_burst_capitalized():
    """burst='Allowed' (capitalized) does not produce burst='allowed'."""
    meta: dict[str, Any] = {"id": "t4", "burst": "Allowed"}
    task = tq.new_task("t4", meta, None)
    assert task.get("burst") != "allowed"


def test_new_task_burst_whitespace():
    """burst=' allowed' (whitespace) does not produce burst='allowed'."""
    meta: dict[str, Any] = {"id": "t5", "burst": " allowed"}
    task = tq.new_task("t5", meta, None)
    assert task.get("burst") != "allowed"


def test_new_task_burst_unrecognized():
    """burst='denied' (unrecognized) does not produce burst='allowed'."""
    meta: dict[str, Any] = {"id": "t6", "burst": "denied"}
    task = tq.new_task("t6", meta, None)
    assert task.get("burst") != "allowed"


def test_new_task_replaces_marker_resets():
    """Replacing a task that omits the marker resets any prior marker."""
    old: dict[str, Any] = {"id": "t7", "burst": "allowed", "created": "2024-01-01"}
    meta: dict[str, Any] = {"id": "t7"}
    task = tq.new_task("t7", meta, old)
    assert task.get("burst") != "allowed"


def test_ingest_round_trip_burst_allowed(tmp_path: Path):
    """Round trip a task with burst=allowed through Queue, inbox and ingest()."""
    q = make(tmp_path, t1="burst: allowed")
    # Assert the task exists and is pending
    task = q.load("t1")
    assert task is not None
    assert task["state"] == "pending"
    # Parse the saved original spec and verify burst is exactly allowed
    spec_text = (q.root / "tasks" / "t1.md").read_text()
    front = tq.parse_front(spec_text)
    assert front["burst"] == "allowed"
    # Check the persisted task
    assert task["burst"] == "allowed"


def test_ingest_round_trip_burst_missing(tmp_path: Path):
    """Round trip a task without burst through Queue, inbox and ingest()."""
    q = make(tmp_path, t2="")
    task = q.load("t2")
    assert task.get("burst") != "allowed"
