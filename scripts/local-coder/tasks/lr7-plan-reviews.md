---
id: lr7-plan-reviews
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [lr7b-hide-reviews]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr7_plan_reviews.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr7_plan_reviews.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_local_queue_scheduling.py tests/aiplatform/test_queue_sampling_clock.py tests/aiplatform/test_su1b_drain_restart.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7_plan_reviews.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7_plan_reviews.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: plan advisory reviews while a reviewer model is loaded

## Goal
Make scripts/local-coder/task_queue.py create review tasks by itself, but only while a reviewer model is loaded. With none loaded, which is the case today, it does nothing. Reviews are advisory, so a fault here is logged and never stops the queue. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """def _finish(q: "Queue", draining: str | None) -> None:
"""
new = '''def plan_reviews(q: "Queue") -> None:
    """Add advisory reviews of finished branches while a reviewer model is loaded.

    Reviews never stop the queue: any fault is logged.
    """
    try:
        loaded = shim.loaded_models()
        if not any(name in loaded for name, _repo in local_review.REVIEWERS):
            return
        path = q.root / local_review.FRONTIER_FILE
        text = path.read_text(errors="replace") if path.is_file() else ""
        frontier, _problems = local_review.frontier_records(text)
        for task_id in local_review.candidates(q.tasks(), frontier):
            q.add_review(task_id, loaded)
    except Exception as err:  # noqa: BLE001 (reviews are advisory; they never stop the queue)
        q.log(f"planning reviews failed: {err}")


def _poll_reviews(
    q: "Queue",
    planner: Callable[["Queue"], None] | None,
    last: float | None,
    draining: str | None,
) -> float | None:
    """Run ``planner`` at most every ``REVIEW_CHECK_S`` seconds; returns when it last ran."""
    if planner is None or draining is not None:
        return last
    at = time.monotonic()
    if last is not None and at - last < REVIEW_CHECK_S:
        return last
    planner(q)
    return at


def _finish(q: "Queue", draining: str | None) -> None:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def supervise(
"""
new = """def supervise(  # noqa: PLR0913 (each hook is its own switch)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    update_check: Callable[[], str | None] = lambda: None,
) -> None:
"""
new = """    update_check: Callable[[], str | None] = lambda: None,
    planner: Callable[[Queue], None] | None = None,
) -> None:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        draining: str | None = None
        last_check = time.monotonic()
"""
new = """        draining: str | None = None
        last_plan: float | None = None
        last_check = time.monotonic()
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            ready = q.eligible()
            now_mono = time.monotonic()
"""
new = """            last_plan = _poll_reviews(q, planner, last_plan, draining)
            ready = q.eligible()
            now_mono = time.monotonic()
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    supervise(q, args.workers, execute, update_check=lambda: update_ready(HERE.parent.parent))
"""
new = """    supervise(
        q,
        args.workers,
        execute,
        update_check=lambda: update_ready(HERE.parent.parent),
        planner=plan_reviews,
    )
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """EXPORT_EVENTS = 40
"""
new = '''REVIEW_CHECK_S = 60
"""Seconds between checks for branches to review."""
EXPORT_EVENTS = 40
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_lr7_plan_reviews.py with exactly this:
```python
# FILE tests/aiplatform/test_lr7_plan_reviews.py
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
```
Leave out the `# FILE` line.

## Read only these
- `grep -n "local_review\|review_job\|"review"" scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
