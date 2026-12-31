"""Replay items are hidden from Brain's attention rows and request_rows but remain in the view."""

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import attention
import task_queue as tq
import work_items


@pytest.fixture
def q(tmp_path: Path) -> tq.Queue:
    """An empty queue folder."""
    return tq.Queue(tmp_path / "q")


def _park(q: tq.Queue, item_id: str) -> None:
    """Create a work folder for *item_id* and park it."""
    folder = q.root / "work" / item_id
    folder.mkdir(parents=True, exist_ok=True)
    work_items.record_state(folder, "park", "a task is stuck", "2026-12-31T00:00:00+00:00")


def _now() -> datetime:
    """A timezone-aware datetime for the rows call."""
    return datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def test_both_idea_and_replay_parked(q: tq.Queue) -> None:
    """With idea-1 and replay-1 parked, rows has exactly one row with idea-1's detail."""
    _park(q, "idea-1")
    _park(q, "replay-1")
    rows = attention.rows(q.root, _now())
    assert len(rows) == 1
    assert rows[0]["detail"] == "idea-1: a task is stuck"


def test_only_replay_parked(q: tq.Queue) -> None:
    """With only replay-1 parked, rows is empty."""
    _park(q, "replay-1")
    rows = attention.rows(q.root, _now())
    assert len(rows) == 0


def test_request_rows_idea_and_replay(q: tq.Queue) -> None:
    """request_rows returns idea-1 when both are parked, empty with only replay-1."""
    _park(q, "idea-1")
    _park(q, "replay-1")
    rows = tq.request_rows(q.root, [])
    ids = [r["id"] for r in rows]
    assert ids == ["idea-1"]

    # Only replay-1 parked
    q2 = tq.Queue(Path(q.root.parent) / "q2")
    _park(q2, "replay-1")
    rows = tq.request_rows(q2.root, [])
    assert rows == []


def test_my_replay_still_in_both(q: tq.Queue) -> None:
    """An item 'my-replay' is still in both lists."""
    _park(q, "my-replay")
    view = work_items.view(q.root)
    assert any(item["id"] == "my-replay" for item in view)
    rows = attention.rows(q.root, _now())
    assert any(r["detail"] == "my-replay: a task is stuck" for r in rows)
    req = tq.request_rows(q.root, [])
    assert any(r["id"] == "my-replay" for r in req)


def test_view_still_has_replay_1(q: tq.Queue) -> None:
    """work_items.view(q.root) still has replay-1."""
    _park(q, "replay-1")
    view = work_items.view(q.root)
    assert any(item["id"] == "replay-1" for item in view)
