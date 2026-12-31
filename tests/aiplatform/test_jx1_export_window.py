"""Tests for export_window and export_view task filtering (issue jx1)."""

import importlib.util
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def _task(id: str, state: str, updated: str | None = None, **extra: Any) -> dict[str, Any]:
    """Build a minimal task dict for export_window tests."""
    return {"id": id, "state": state, "updated": updated, **extra}


# --- export_window tests ---


def test_fewer_tasks_than_limit_all_kept_in_order() -> None:
    """Fewer tasks than the limit: all of them, in the same order."""
    tasks = [
        _task("a", "running", "2025-01-01"),
        _task("b", "done", "2025-01-02"),
        _task("c", "blocked", "2025-01-03"),
    ]
    result = tq.export_window(tasks, limit=10)
    assert result is not tasks  # new list
    assert [t["id"] for t in result] == ["a", "b", "c"]


def test_limit_3_running_last_id_keeps_running_and_two_newest_done() -> None:
    """Limit 3 with one running task whose id sorts last and five done ones.

    The running one is kept, with the two newest done ones, in the input's order.
    """
    tasks = [
        _task("done1", "done", "2025-01-01"),
        _task("done2", "done", "2025-01-02"),
        _task("done3", "done", "2025-01-03"),
        _task("done4", "done", "2025-01-04"),
        _task("done5", "done", "2025-01-05"),
        _task("zzz-running", "running", "2025-01-06"),
    ]
    result = tq.export_window(tasks, limit=3)
    # Running task first, then two newest done (done5, done4)
    # In input order: done5, done4, zzz-running
    ids = [t["id"] for t in result]
    assert len(result) == 3
    assert "zzz-running" in ids
    assert "done5" in ids
    assert "done4" in ids
    # Check input list unchanged
    assert [t["id"] for t in tasks] == [
        "done1",
        "done2",
        "done3",
        "done4",
        "done5",
        "zzz-running",
    ]


def test_limit_1_running_wins() -> None:
    """Limit 1 with a pending, a review, a blocked and a running task: the running one."""
    tasks = [
        _task("a", "pending", "2025-01-01"),
        _task("b", "review", "2025-01-02"),
        _task("c", "blocked", "2025-01-03"),
        _task("d", "running", "2025-01-04"),
    ]
    result = tq.export_window(tasks, limit=1)
    assert len(result) == 1
    assert result[0]["id"] == "d"


def test_limit_1_blocked_wins_without_running() -> None:
    """Without running, the blocked one."""
    tasks = [
        _task("a", "pending", "2025-01-01"),
        _task("b", "review", "2025-01-02"),
        _task("c", "blocked", "2025-01-03"),
    ]
    result = tq.export_window(tasks, limit=1)
    assert len(result) == 1
    assert result[0]["id"] == "c"


def test_limit_1_pending_wins_without_blocked() -> None:
    """Without blocked, the pending one."""
    tasks = [
        _task("a", "pending", "2025-01-01"),
        _task("b", "review", "2025-01-02"),
    ]
    result = tq.export_window(tasks, limit=1)
    assert len(result) == 1
    assert result[0]["id"] == "a"


def test_more_open_than_limit_no_closed_kept() -> None:
    """More open tasks than the limit: no closed task is kept, even one updated later."""
    tasks = [
        _task("done1", "done", "2025-01-10"),
        _task("r1", "running", "2025-01-01"),
        _task("r2", "running", "2025-01-02"),
        _task("r3", "running", "2025-01-03"),
        _task("b1", "blocked", "2025-01-04"),
    ]
    result = tq.export_window(tasks, limit=3)
    ids = [t["id"] for t in result]
    assert len(result) == 3
    assert "done1" not in ids
    # Should be the three newest running tasks (r3, r2, r1)
    assert "r3" in ids
    assert "r2" in ids
    assert "r1" in ids


def test_updated_missing_or_none_dropped_before_task_with_one() -> None:
    """Updated missing or None: dropped before a task that has one, and nothing raises."""
    tasks = [
        _task("a", "running"),  # no updated key
        _task("b", "running", None),  # updated is None
        _task("c", "running", "2025-01-03"),
    ]
    result = tq.export_window(tasks, limit=2)
    # c has the newest updated, so it is kept. a and b are both "oldest".
    # The spec says return in the order they had in tasks, so a (index 0)
    # comes before c (index 2).
    assert len(result) == 2
    assert result[0]["id"] == "a"
    assert result[1]["id"] == "c"
    # No exception raised


def test_input_list_unchanged() -> None:
    """The input list is unchanged afterwards."""
    tasks = [
        _task("a", "running", "2025-01-01"),
        _task("b", "done", "2025-01-02"),
    ]
    original_ids = [t["id"] for t in tasks]
    tq.export_window(tasks, limit=1)
    assert [t["id"] for t in tasks] == original_ids


def test_superseded_later_than_pending_keeps_pending() -> None:
    """Limit 1: a superseded task updated later than a pending one; the pending one is kept."""
    tasks = [
        _task("a", "pending", "2025-01-01"),
        _task("b", "superseded", "2025-01-02"),
    ]
    result = tq.export_window(tasks, limit=1)
    assert len(result) == 1
    assert result[0]["id"] == "a"


def test_cancelled_later_than_pending_keeps_pending() -> None:
    """Limit 1: a cancelled task updated later than a pending one; the pending one is kept."""
    tasks = [
        _task("a", "pending", "2025-01-01"),
        _task("b", "cancelled", "2025-01-02"),
    ]
    result = tq.export_window(tasks, limit=1)
    assert len(result) == 1
    assert result[0]["id"] == "a"


def test_review_later_than_pending_keeps_pending() -> None:
    """Limit 1: a review task updated later than a pending one; the pending one is kept."""
    tasks = [
        _task("a", "pending", "2025-01-01"),
        _task("b", "review", "2025-01-02"),
    ]
    result = tq.export_window(tasks, limit=1)
    assert len(result) == 1
    assert result[0]["id"] == "a"


def test_waiting_tasks_push_out_only_the_oldest_reviews() -> None:
    """Limit 4: three review tasks and two older pending tasks.

    Pending has higher priority than review, so p1, p2 come first.
    The oldest review (r1) is pushed out.
    Kept ids in original order: r2, r3, p1, p2.
    """
    tasks = [
        _task("r1", "review", "2025-01-01"),
        _task("r2", "review", "2025-01-02"),
        _task("r3", "review", "2025-01-03"),
        _task("p1", "pending", "2025-01-01"),
        _task("p2", "pending", "2025-01-02"),
    ]
    result = tq.export_window(tasks, limit=4)
    ids = [t["id"] for t in result]
    assert ids == ["r2", "r3", "p1", "p2"]


def test_three_closed_two_newest_kept() -> None:
    """Limit 2: three closed tasks, one each of done, superseded and cancelled.

    With different updated times: the two newest are kept, whatever their state.
    """
    tasks = [
        _task("a", "done", "2025-01-01"),
        _task("b", "superseded", "2025-01-03"),
        _task("c", "cancelled", "2025-01-02"),
    ]
    result = tq.export_window(tasks, limit=2)
    ids = [t["id"] for t in result]
    assert len(result) == 2
    assert "b" in ids  # newest
    assert "c" in ids  # second newest
    assert "a" not in ids  # oldest


def test_two_running_newer_kept() -> None:
    """Limit 1: two running tasks where the older one comes first in the list.

    The newer is kept.
    """
    tasks = [
        _task("a", "running", "2025-01-01"),
        _task("b", "running", "2025-01-02"),
    ]
    result = tq.export_window(tasks, limit=1)
    assert len(result) == 1
    assert result[0]["id"] == "b"


# --- export_view tests ---


def test_export_view_limits_tasks_and_keeps_counts() -> None:
    """export_view on a real queue with many done tasks and one running task.

    At most EXPORT_TASKS tasks, the running one among them, and the exported
    counts still count every task.
    """
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        q = tq.Queue(tmp_path / "q")

        # Ingest one spec to load the task, then build the rest in memory
        text = "---\nid: done0000\ndata_class: public\n---\n# Task done0000\n"
        (q.root / "inbox" / "done0000.md").write_text(text)
        q.ingest()

        # Build tasks in memory: EXPORT_TASKS + 5 done tasks and one running task
        tasks = [q.tasks()[0]]  # the ingested task
        for i in range(1, tq.EXPORT_TASKS + 5):
            tasks.append(dict(tasks[0], id=f"done{i:04d}", state="done", updated="2025-01-01"))
        # One running task whose id sorts last
        tasks.append(dict(tasks[0], id="zzz-running", state="running", updated="2025-01-02"))

        by_id = {t["id"]: t for t in tasks}
        counts: dict[str, int] = {"done": tq.EXPORT_TASKS + 5, "running": 1}

        view = tq.export_view(q, tasks, by_id, counts)

        # counts should still count every task
        assert view["counts"] == {"done": tq.EXPORT_TASKS + 5, "running": 1}

        # exactly EXPORT_TASKS tasks are exported
        assert len(view["tasks"]) == tq.EXPORT_TASKS

        # the running task should be among the exported tasks
        exported_ids = [t["id"] for t in view["tasks"]]
        assert "zzz-running" in exported_ids
