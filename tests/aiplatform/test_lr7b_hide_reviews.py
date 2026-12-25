"""Tests that Brain's export shows no reviews."""

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

SHA, BASE = "a" * 40, "b" * 40


def _review(q: Any) -> dict[str, Any]:
    """The review task the queue makes for ``a``."""
    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review"}, None)
    task.update(reviews="a", review_sha=SHA, review_base=BASE, review_model="qwen3.6-27b")
    q.save(task, "queued")
    return task


def _view(q: Any) -> dict[str, Any]:
    """What Brain gets."""
    tasks = q.tasks()
    counts: dict[str, int] = {}
    for t in tasks:
        counts[t["state"]] = counts.get(t["state"], 0) + 1
    view: dict[str, Any] = tq.export_view(q, tasks, {t["id"]: t for t in tasks}, counts)
    return view


def _queue(tmp_path: Path) -> Any:
    """A queue with the code task ``a`` in review."""
    q = tq.Queue(tmp_path / "q")
    q.save(
        tq.new_task("a", {"data_class": "public"}, None) | {"state": "review"},
        "review",
        "4 checks passed",
    )
    return q


def test_reviews_and_their_findings_stay_out(tmp_path: Path) -> None:
    """No review task, no finding and no event about either is exported."""
    q = _queue(tmp_path)
    q.claim(_review(q))
    record = {"verdict": "changes", "findings": [{"why": "made-up finding"}]}
    q.save(q.load("a") | {"local_review": record}, "local_review")
    view = _view(q)
    text = json.dumps(view)
    for word in ("rv-a", "local_review", "review_sha", "review_base", "review_model", "made-up"):
        assert word not in text
    assert [t["id"] for t in view["tasks"]] == ["a"]
    assert view["counts"] == {"review": 1}
    assert [(e["id"], e["event"]) for e in view["events"]] == [("a", "review")]
    assert sum(hour["started"] for hour in view["activity"]) == 0


def test_many_reviews_do_not_push_out_other_events(tmp_path: Path) -> None:
    """The list of latest events skips reviews before it is cut."""
    q = _queue(tmp_path)
    for _ in range(tq.EXPORT_EVENTS + 5):
        _review(q)
    assert [e["id"] for e in _view(q)["events"]] == ["a"]


def test_without_reviews_the_view_is_as_before(tmp_path: Path) -> None:
    """Code tasks, their counts, their events and their activity are all there."""
    q = _queue(tmp_path)
    q.claim(tq.new_task("b", {"data_class": "public"}, None))
    view = _view(q)
    assert [t["id"] for t in view["tasks"]] == ["a", "b"]
    assert view["counts"] == {"review": 1, "running": 1}
    assert [(e["id"], e["event"]) for e in view["events"]] == [("b", "claimed"), ("a", "review")]
    assert view["events"][1]["note"] == "4 checks passed"
    assert sum(hour["started"] for hour in view["activity"]) == 1
