"""Tests for keeping an ordinary approval while opt-in stays enabled."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

ex = pytest.importorskip("tests.aiplatform.test_wp2_step_items")

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """A queue with one new request."""
    queue = tq.Queue(tmp_path / "q")
    folder = queue.root / ex.wi.FOLDER / ex.ITEM
    folder.mkdir(parents=True)
    (folder / ex.wi.REQUEST).write_text("secret words")
    return queue


def _event_count(q: Any) -> int:
    """Number of lines in the events file."""
    events_file = q.root / "events.jsonl"
    if not events_file.exists():
        return 0
    return len(events_file.read_text().splitlines())


def _last_events(q: Any, n: int = 1) -> list[Any]:
    """The last *n* events from the queue's history."""
    events_file = q.root / "events.jsonl"
    lines = events_file.read_text().splitlines()
    return [json.loads(line) for line in lines[-n:]]


def test_ordinary_approval_stays_with_opt_in_enabled(q: Any) -> None:
    """An ordinary approval persists while the opt-in switch remains."""
    ex.built(q, local_review=ex.APPROVES)
    # Write the opt-in (DECIDE) regular file in this synthetic queue only.
    (q.root / tq.DECIDE).write_text("")
    # First call: the last task should be approved.
    tq.step_items(q)
    count_before = _event_count(q)
    last_task = ex.CHAIN[-1]
    assert q.load(last_task)["review"] == "approve"
    assert _last_events(q, 1)[0]["event"] == "approved"
    # Two more calls: no repeated 'approval withdrawn' or 'approved' events.
    tq.step_items(q)
    assert _event_count(q) == count_before
    tq.step_items(q)
    assert _event_count(q) == count_before
    # Delete ONLY the opt-in file created by the test.
    (q.root / tq.DECIDE).unlink()
    # Now the last approval disappears.
    tq.step_items(q)
    assert _last_events(q, 1)[0]["event"] == "approval withdrawn"
    assert q.load(last_task).get("review") is None
