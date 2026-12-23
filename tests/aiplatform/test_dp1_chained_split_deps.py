"""Tests for chained split dependencies in the task queue."""

import importlib.util
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None

tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def _make_queue(tmp_path: Path) -> Any:
    """Create an empty queue under tmp_path."""
    return tq.Queue(tmp_path / "q")


def _save(q: Any, task: dict[str, Any]) -> None:
    """Save a task dict to the queue."""
    q.save(task, "test")


def test_split_chain_base_for_and_no_wait(tmp_path: Path) -> None:
    """Old superseded by a and b, b depends on a, c depends on old: no wait, base is local/b."""
    q = _make_queue(tmp_path)
    old = tq.new_task("old", {"depends_on": [], "data_class": "public"}, None)
    a = tq.new_task("a", {"depends_on": [], "data_class": "public"}, None)
    b = tq.new_task("b", {"depends_on": ["a"], "data_class": "public"}, None)
    c = tq.new_task("c", {"depends_on": ["old"], "data_class": "public"}, None)

    old["state"] = "superseded"
    old["replaced_by"] = ["a", "b"]
    a["state"] = "review"
    a["branch"] = "local/a"
    b["state"] = "review"
    b["branch"] = "local/b"
    c["state"] = "pending"

    _save(q, old)
    _save(q, a)
    _save(q, b)
    _save(q, c)

    task_c = q.load("c")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(task_c, by_id) is None
    assert q.base_for(task_c) == "refs/heads/local/b"


def test_split_chain_reversed_order(tmp_path: Path) -> None:
    """replaced_by in order [b, a] gives the same result."""
    q = _make_queue(tmp_path)
    old = tq.new_task("old", {"depends_on": [], "data_class": "public"}, None)
    a = tq.new_task("a", {"depends_on": [], "data_class": "public"}, None)
    b = tq.new_task("b", {"depends_on": ["a"], "data_class": "public"}, None)
    c = tq.new_task("c", {"depends_on": ["old"], "data_class": "public"}, None)

    old["state"] = "superseded"
    old["replaced_by"] = ["b", "a"]
    a["state"] = "review"
    a["branch"] = "local/a"
    b["state"] = "review"
    b["branch"] = "local/b"
    c["state"] = "pending"

    _save(q, old)
    _save(q, a)
    _save(q, b)
    _save(q, c)

    task_c = q.load("c")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(task_c, by_id) is None
    assert q.base_for(task_c) == "refs/heads/local/b"


def test_nested_split_base(tmp_path: Path) -> None:
    """B was split again into d which depends on a: base is local/d."""
    q = _make_queue(tmp_path)
    old = tq.new_task("old", {"depends_on": [], "data_class": "public"}, None)
    a = tq.new_task("a", {"depends_on": [], "data_class": "public"}, None)
    b = tq.new_task("b", {"depends_on": ["a"], "data_class": "public"}, None)
    d = tq.new_task("d", {"depends_on": ["a"], "data_class": "public"}, None)
    c = tq.new_task("c", {"depends_on": ["old"], "data_class": "public"}, None)

    old["state"] = "superseded"
    old["replaced_by"] = ["a", "b"]
    b["state"] = "superseded"
    b["replaced_by"] = ["d"]
    a["state"] = "review"
    a["branch"] = "local/a"
    d["state"] = "review"
    d["branch"] = "local/d"
    c["state"] = "pending"

    _save(q, old)
    _save(q, a)
    _save(q, b)
    _save(q, d)
    _save(q, c)

    task_c = q.load("c")
    {t["id"]: t for t in q.tasks()}
    assert q.base_for(task_c) == "refs/heads/local/d"


def test_no_link_between_review_deps(tmp_path: Path) -> None:
    """A and b in review without a link: waiting_reason is the text."""
    q = _make_queue(tmp_path)
    old = tq.new_task("old", {"depends_on": [], "data_class": "public"}, None)
    a = tq.new_task("a", {"depends_on": [], "data_class": "public"}, None)
    b = tq.new_task("b", {"depends_on": [], "data_class": "public"}, None)
    c = tq.new_task("c", {"depends_on": ["old"], "data_class": "public"}, None)

    old["state"] = "superseded"
    old["replaced_by"] = ["a", "b"]
    a["state"] = "review"
    a["branch"] = "local/a"
    b["state"] = "review"
    b["branch"] = "local/b"
    c["state"] = "pending"

    _save(q, old)
    _save(q, a)
    _save(q, b)
    _save(q, c)

    task_c = q.load("c")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(task_c, by_id) == (
        "more than one dependency awaits review; merge one first"
    )


def test_one_done_one_review(tmp_path: Path) -> None:
    """A done and b in review: base is local/b."""
    q = _make_queue(tmp_path)
    old = tq.new_task("old", {"depends_on": [], "data_class": "public"}, None)
    a = tq.new_task("a", {"depends_on": [], "data_class": "public"}, None)
    b = tq.new_task("b", {"depends_on": ["a"], "data_class": "public"}, None)
    c = tq.new_task("c", {"depends_on": ["old"], "data_class": "public"}, None)

    old["state"] = "superseded"
    old["replaced_by"] = ["a", "b"]
    a["state"] = "done"
    a["branch"] = "local/a"
    b["state"] = "review"
    b["branch"] = "local/b"
    c["state"] = "pending"

    _save(q, old)
    _save(q, a)
    _save(q, b)
    _save(q, c)

    task_c = q.load("c")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(task_c, by_id) is None
    assert q.base_for(task_c) == "refs/heads/local/b"


def test_both_done(tmp_path: Path) -> None:
    """Both a and b done: base is origin/main."""
    q = _make_queue(tmp_path)
    old = tq.new_task("old", {"depends_on": [], "data_class": "public"}, None)
    a = tq.new_task("a", {"depends_on": [], "data_class": "public"}, None)
    b = tq.new_task("b", {"depends_on": ["a"], "data_class": "public"}, None)
    c = tq.new_task("c", {"depends_on": ["old"], "data_class": "public"}, None)

    old["state"] = "superseded"
    old["replaced_by"] = ["a", "b"]
    a["state"] = "done"
    a["branch"] = "local/a"
    b["state"] = "done"
    b["branch"] = "local/b"
    c["state"] = "pending"

    _save(q, old)
    _save(q, a)
    _save(q, b)
    _save(q, c)

    task_c = q.load("c")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(task_c, by_id) is None
    assert q.base_for(task_c) == "origin/main"


def test_three_in_review_with_extra(tmp_path: Path) -> None:
    """Three in review, b on a, and e alone: still waiting."""
    q = _make_queue(tmp_path)
    old = tq.new_task("old", {"depends_on": [], "data_class": "public"}, None)
    a = tq.new_task("a", {"depends_on": [], "data_class": "public"}, None)
    b = tq.new_task("b", {"depends_on": ["a"], "data_class": "public"}, None)
    e = tq.new_task("e", {"depends_on": [], "data_class": "public"}, None)
    c = tq.new_task("c", {"depends_on": ["old", "e"], "data_class": "public"}, None)

    old["state"] = "superseded"
    old["replaced_by"] = ["a", "b"]
    a["state"] = "review"
    a["branch"] = "local/a"
    b["state"] = "review"
    b["branch"] = "local/b"
    e["state"] = "review"
    e["branch"] = "local/e"
    c["state"] = "pending"

    _save(q, old)
    _save(q, a)
    _save(q, b)
    _save(q, e)
    _save(q, c)

    task_c = q.load("c")
    by_id = {t["id"]: t for t in q.tasks()}
    assert (
        q.waiting_reason(task_c, by_id) == "more than one dependency awaits review; merge one first"
    )


def test_mutual_review_deps(tmp_path: Path) -> None:
    """A and b in review that depend on each other: review_tips returns both, c keeps waiting."""
    q = _make_queue(tmp_path)
    old = tq.new_task("old", {"depends_on": [], "data_class": "public"}, None)
    a = tq.new_task("a", {"depends_on": ["b"], "data_class": "public"}, None)
    b = tq.new_task("b", {"depends_on": ["a"], "data_class": "public"}, None)
    c = tq.new_task("c", {"depends_on": ["old"], "data_class": "public"}, None)

    old["state"] = "superseded"
    old["replaced_by"] = ["a", "b"]
    a["state"] = "review"
    a["branch"] = "local/a"
    b["state"] = "review"
    b["branch"] = "local/b"
    c["state"] = "pending"

    _save(q, old)
    _save(q, a)
    _save(q, b)
    _save(q, c)

    by_id = {t["id"]: t for t in q.tasks()}
    tips = tq.review_tips(["a", "b"], by_id)
    assert set(tips) == {"a", "b"}

    task_c = q.load("c")
    assert (
        q.waiting_reason(task_c, by_id) == "more than one dependency awaits review; merge one first"
    )


def test_single_review_dep(tmp_path: Path) -> None:
    """One dependency in review: as before, its own branch."""
    q = _make_queue(tmp_path)
    old = tq.new_task("old", {"depends_on": [], "data_class": "public"}, None)
    a = tq.new_task("a", {"depends_on": [], "data_class": "public"}, None)
    c = tq.new_task("c", {"depends_on": ["old"], "data_class": "public"}, None)

    old["state"] = "superseded"
    old["replaced_by"] = ["a"]
    a["state"] = "review"
    a["branch"] = "local/a"
    c["state"] = "pending"

    _save(q, old)
    _save(q, a)
    _save(q, c)

    task_c = q.load("c")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(task_c, by_id) is None
    assert q.base_for(task_c) == "refs/heads/local/a"
