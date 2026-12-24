"""Tests that a review's verdict lands on the reviewed task and changes nothing else."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

SHA, BASE = "a" * 40, "b" * 40
RECORD = {"verdict": "changes", "blocks": True, "sha": SHA}


def _review(q: Any) -> dict[str, Any]:
    """The review task the queue makes for ``a``."""
    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review"}, None)
    task.update(reviews="a", review_sha=SHA, review_base=BASE, review_model="qwen3.6-27b")
    q.save(task, "queued")
    return task


def _queue(tmp_path: Path) -> Any:
    """A queue with ``a`` waiting for review and its review task running."""
    q = tq.Queue(tmp_path / "q")
    task = tq.new_task("a", {}, None)
    task.update(state="review", branch="local/a", sha=SHA)
    q.save(task, "review")
    q.claim(_review(q))
    return q


def _good() -> dict[str, Any]:
    """The outcome of a review with a verdict."""
    return {"ok": True, "branch": None, "note": "advisory: changes", "local_review": dict(RECORD)}


def test_a_verdict_is_stored_and_approves_nothing(tmp_path: Path) -> None:
    """The reviewed task gets the record only; the review task is done and has no branch."""
    q = _queue(tmp_path)
    before = q.load("a")
    q.finish(q.load("rv-a"), _good())
    after = q.load("a")
    assert after.pop("local_review") == RECORD
    assert after | {"updated": 0} == before | {"updated": 0}
    review = q.load("rv-a")
    assert (review["state"], review["branch"]) == ("done", None)
    assert review["note"] == "advisory: changes"
    assert "local_review" not in review["history"][-1]


@pytest.mark.parametrize("change", [{"sha": "c" * 40}, {"state": "pending"}, {"state": "running"}])
def test_a_verdict_on_changed_work_is_dropped(tmp_path: Path, change: dict[str, str]) -> None:
    """A new commit or a new attempt since then: the verdict is about something else."""
    q = _queue(tmp_path)
    q.save(q.load("a") | change, "changed")
    q.finish(q.load("rv-a"), _good())
    assert "local_review" not in q.load("a")
    assert q.load("rv-a")["state"] == "done"


def test_the_reviewed_task_may_be_gone_or_older(tmp_path: Path) -> None:
    """A missing task is no error, and a task without a commit still gets the verdict."""
    q = _queue(tmp_path)
    task = q.load("a")
    del task["sha"]
    q.save(task, "older")
    q.store_local_review(q.load("rv-a"), RECORD)
    assert q.load("a")["local_review"] == RECORD
    (q.root / "tasks" / "a.json").unlink()
    q.finish(q.load("rv-a"), _good())
    assert q.load("rv-a")["state"] == "done"


def test_the_last_failure_is_recorded(tmp_path: Path) -> None:
    """The first failure is tried again; the last ends the review and stores why."""
    q = _queue(tmp_path)
    q.finish(q.load("rv-a"), {"ok": False, "note": "no usable verdict: made-up"})
    assert q.load("rv-a")["state"] == "pending"
    assert "local_review" not in q.load("a")
    q.finish(q.claim(q.load("rv-a")), {"ok": False, "note": "x" * 300})
    assert q.load("rv-a")["state"] == "cancelled"
    record = q.load("a")["local_review"]
    assert (record["verdict"], record["error"]) == ("none", "x" * 200)
    assert (record["sha"], record["model"]) == (SHA, "qwen3.6-27b")
    assert q.load("a")["state"] == "review"


@pytest.mark.parametrize(
    ("attempts", "outcome"),
    [
        (1, {"exit_status": "TimeExceeded"}),
        (2, {"exit_status": "LimitsExceeded"}),
        (1, {"final": True}),
    ],
)
def test_a_review_never_asks_for_attention(
    tmp_path: Path, attempts: int, outcome: dict[str, Any]
) -> None:
    """A review out of tries is cancelled, never blocked, and gets no extra attempt."""
    q = _queue(tmp_path)
    task = q.load("rv-a") | {"attempts": attempts}
    q.finish(task, {"ok": False, "note": "made-up"} | outcome)
    review = q.load("rv-a")
    assert (review["state"], review["max_attempts"]) == ("cancelled", 2)
    assert q.load("a")["local_review"]["verdict"] == "none"


def test_trouble_outside_the_review_is_tried_again_then_dropped(tmp_path: Path) -> None:
    """Trouble with the machine says nothing about the branch, so no record is stored."""
    q = _queue(tmp_path)
    states = []
    for _ in range(tq.INTERRUPT_CAP):
        q.finish(q.load("rv-a"), {"ok": False, "infra": True, "note": "made-up"})
        states.append(q.load("rv-a")["state"])
        if states[-1] == "pending":
            q.claim(q.load("rv-a"))
    assert states == ["pending"] * (tq.INTERRUPT_CAP - 1) + ["cancelled"]
    assert "local_review" not in q.load("a")


def test_a_code_task_ends_as_before(tmp_path: Path) -> None:
    """Success waits for review, and a code task out of tries is blocked."""
    q = _queue(tmp_path)
    q.finish(q.claim(q.load("a")), {"ok": True, "branch": "local/a", "note": "fine"})
    assert q.load("a")["state"] == "review"
    q.finish(q.load("a") | {"attempts": 2}, {"ok": False, "note": "made-up"})
    assert q.load("a")["state"] == "blocked"
