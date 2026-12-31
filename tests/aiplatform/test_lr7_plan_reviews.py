"""Tests that the queue plans reviews only while a reviewer model is loaded."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

SHA, BASE = "a" * 40, "b" * 40
REVIEWER = "qwen3.6-27b"


def _queue(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, loaded: list[str]) -> Any:
    """A queue with the finished code task ``a`` while these models are loaded."""
    q = tq.Queue(tmp_path / "q")
    text = "---\nid: a\ndata_class: public\n---\n# A task\n\nMade-up body.\n"
    (q.root / "inbox" / "a.md").write_text(text)
    q.ingest()
    q.save(q.load("a") | {"state": "review", "branch": "local/a", "sha": SHA}, "review")
    monkeypatch.setattr(tq.shim, "loaded_models", lambda: loaded)
    monkeypatch.setattr(tq, "branch_commits", lambda _id, sha: (sha, BASE))
    # These tests cover ordinary review planning, not seed scenarios.
    # Patch load_seeds so the queue never tries to read the real catalog,
    # and patch build so it fails if seed planning is accidentally triggered.
    monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: [])
    monkeypatch.setattr(
        tq.seeded_review,
        "build",
        lambda seed, ref, git: pytest.fail("build must not be reached in review planning tests"),
    )
    return q


@pytest.mark.parametrize(
    ("loaded", "ids"), [([REVIEWER], ["a", "rv-a"]), (["some-coder"], ["a"]), ([], ["a"])]
)
def test_reviews_wait_for_a_reviewer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, loaded: list[str], ids: list[str]
) -> None:
    """Nothing is planned until a reviewer model is loaded."""
    q = _queue(monkeypatch, tmp_path, loaded)
    tq.plan_reviews(q)
    assert sorted(t["id"] for t in q.tasks()) == ids


def test_one_commit_is_reviewed_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A review is not repeated in any state until the branch has a new commit."""
    q = _queue(monkeypatch, tmp_path, [REVIEWER])
    tq.plan_reviews(q)
    for state in ("pending", "done", "cancelled"):
        q.save(q.load("rv-a") | {"state": state, "attempts": 2}, state)
        tq.plan_reviews(q)
        assert (q.load("rv-a")["state"], q.load("rv-a")["attempts"]) == (state, 2)
    q.save(q.load("a") | {"sha": "c" * 40}, "review")
    tq.plan_reviews(q)
    review = q.load("rv-a")
    assert (review["state"], review["attempts"], review["review_sha"]) == ("pending", 0, "c" * 40)


def test_merged_work_is_reviewed_when_a_verdict_exists(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A merged task is reviewed only to compare with the verdict in the queue's file."""
    q = _queue(monkeypatch, tmp_path, [REVIEWER])
    q.save(q.load("a") | {"state": "done"}, "done")
    tq.plan_reviews(q)
    assert [t["id"] for t in q.tasks()] == ["a"]
    line = b'\xff\n{"id": "a", "verdict": "fix"}\n'
    (q.root / tq.local_review.FRONTIER_FILE).write_bytes(line)
    tq.plan_reviews(q)
    assert sorted(t["id"] for t in q.tasks()) == ["a", "rv-a"]


def test_a_fault_never_stops_the_queue(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Planning is advisory: a fault is logged."""
    q = _queue(monkeypatch, tmp_path, [])

    def boom() -> list[str]:
        raise RuntimeError("made-up fault")

    logged: list[str] = []
    monkeypatch.setattr(tq.shim, "loaded_models", boom)
    monkeypatch.setattr(q, "log", logged.append)
    tq.plan_reviews(q)
    assert len(logged) == 1 and "made-up fault" in logged[0]


def test_poll_reviews_keeps_its_pace(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The first check is at once, the next a minute later, and none while draining."""
    q = tq.Queue(tmp_path / "q")
    clock = {"now": 5.0}
    calls: list[float] = []
    monkeypatch.setattr(tq.time, "monotonic", lambda: clock["now"])

    def planner(_q: Any) -> None:
        calls.append(clock["now"])

    last = tq._poll_reviews(q, planner, None, None)
    for at in (64.9, 65.0):
        clock["now"] = at
        last = tq._poll_reviews(q, planner, last, None)
    assert (calls, last) == ([5.0, 65.0], 65.0)
    clock["now"] = 500.0
    assert tq._poll_reviews(q, planner, last, "c" * 40) == 65.0
    assert tq._poll_reviews(q, None, last, None) == 65.0
    assert calls == [5.0, 65.0]


def test_a_planned_review_runs_in_the_same_pass(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The supervisor runs the review its planner just added."""
    q = _queue(monkeypatch, tmp_path, [REVIEWER])
    ran: list[str] = []

    def runner(task: Any, _base: str, _q: Any) -> dict[str, Any]:
        ran.append(task["id"])
        return {"ok": True, "branch": None, "note": "made-up"}

    tq.supervise(q, 1, runner, 0.01, planner=tq.plan_reviews)
    assert ran == ["rv-a"]


def test_an_update_stops_the_planning(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """While the queue waits to restart, no review is added."""
    q = _queue(monkeypatch, tmp_path, [REVIEWER])
    monkeypatch.setattr(tq, "UPDATE_CHECK_S", 0)
    planner = tq.plan_reviews
    tq.supervise(q, 1, tq.execute, 0.01, update_check=lambda: "c" * 40, planner=planner)
    assert [t["id"] for t in q.tasks()] == ["a"]
