"""Tests for the local task queue's scheduling (decision 230)."""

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
        text = f"---\nid: {task_id}\n{extra}---\n# Task {task_id}\n"
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def set_state(q: Any, task_id: str, state: str, **fields: Any) -> None:
    """Set a task's state and any other fields, and save it."""
    task = q.load(task_id)
    task.update(state=state, **fields)
    q.save(task, "test")


def test_eligible_orders_by_priority(tmp_path: Path) -> None:
    """eligible() orders by priority: a=30, b=10 gives [b, a]."""
    q = make(tmp_path, a="priority: 30\n", b="priority: 10\n")
    ids = [t["id"] for t in q.eligible()]
    assert ids == ["b", "a"]


def test_dependency_pending_not_eligible(tmp_path: Path) -> None:
    """A task whose dependency is pending is not eligible; after dep is review it is."""
    q = make(tmp_path, a="priority: 10\n", b="depends_on: [a]\npriority: 20\n")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("b"), by_id)
    assert "a" in reason
    set_state(q, "a", "review", branch="local/a")
    eligible = q.eligible()
    assert any(t["id"] == "b" for t in eligible)


def test_unknown_dependency(tmp_path: Path) -> None:
    """An unknown dependency gives a reason containing 'unknown dependency'."""
    q = make(tmp_path, a="depends_on: [nonexistent]\n")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("a"), by_id)
    assert "unknown dependency" in reason


def test_two_deps_in_review(tmp_path: Path) -> None:
    """Two dependencies both in review keep the task waiting; reason contains 'more than one'."""
    q = make(tmp_path, a="priority: 10\n", b="priority: 10\n", c="depends_on: [a, b]\n")
    set_state(q, "a", "review", branch="local/a")
    set_state(q, "b", "review", branch="local/b")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("c"), by_id)
    assert "more than one" in reason


def test_base_for_review_and_done(tmp_path: Path) -> None:
    """base_for gives refs/heads/local/a while a is in review, and origin/main once done."""
    q = make(tmp_path, a="priority: 10\n", b="depends_on: [a]\n")
    set_state(q, "a", "review", branch="local/a")
    assert q.base_for(q.load("b")) == "refs/heads/local/a"
    set_state(q, "a", "done")
    assert q.base_for(q.load("b")) == "origin/main"


def test_finish_failure_then_blocked(tmp_path: Path) -> None:
    """After claim, finish ok=False attempt 1 sets pending; second sets blocked."""
    q = make(tmp_path, a="max_attempts: 2\n")
    task = q.load("a")
    q.claim(task)
    q.finish(task, {"ok": False, "note": "agent ended LimitsExceeded"})
    task = q.load("a")
    assert task["state"] == "pending"
    assert task["attempts"] == 1
    q.claim(task)
    q.finish(task, {"ok": False, "note": "agent ended LimitsExceeded"})
    task = q.load("a")
    assert task["state"] == "blocked"
    assert task["note"] == "agent ended LimitsExceeded"


def test_finish_success_sets_review(tmp_path: Path) -> None:
    """Finish with ok=True sets review and branch."""
    q = make(tmp_path, a="")
    task = q.load("a")
    q.claim(task)
    q.finish(task, {"ok": True, "branch": "local/a", "note": "3 checks passed"})
    task = q.load("a")
    assert task["state"] == "review"
    assert task["branch"] == "local/a"


def test_finish_infra_failure(tmp_path: Path) -> None:
    """Finish with infra=True leaves attempts==0, state pending, not_before later than now."""
    q = make(tmp_path, a="")
    task = q.load("a")
    q.claim(task)
    q.finish(task, {"ok": False, "infra": True, "note": "docker down"})
    task = q.load("a")
    assert task["attempts"] == 0
    assert task["state"] == "pending"
    assert task["not_before"] is not None
    assert task["not_before"] > tq.now()
    assert q.eligible() == []
