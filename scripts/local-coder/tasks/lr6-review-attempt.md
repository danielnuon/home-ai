---
id: lr6-review-attempt
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [lr6a-review-run]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr6_review_attempt.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr6_review_attempt.py tests/aiplatform/test_lr6a_review_run.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_lt1_limit_policy.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6_review_attempt.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6_review_attempt.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: store a review's verdict on the reviewed task

## Goal
In scripts/local-coder/task_queue.py, `review_attempt` returns its record in the outcome as `local_review`. Store it on the reviewed task. It is advisory: it never sets `review` and never changes the state of the reviewed task. A review ends `done` or `cancelled`, never `blocked`, so it never asks for attention. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """        self._write_metrics(task, outcome)
        task["history"] = [*task.get("history", []), outcome | {"time": now()}][-10:]
"""
new = """        self._write_metrics(task, outcome)
        record = outcome.pop("local_review", None)  # findings stay out of the history
        task["history"] = [*task.get("history", []), outcome | {"time": now()}][-10:]
        if task.get("job") == "review" and self._finish_review(task, outcome, record):
            return
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    def write_status(self) -> None:
"""
new = '''    def store_local_review(self, task: Task, record: dict[str, Any]) -> None:
        """Put an advisory verdict on the task it is about, and change nothing else there.

        Dropped when that task is gone, is being worked on again, or has a newer commit.
        """
        reviewed = self._maybe_load(str(task.get("reviews")))
        if (
            reviewed is None
            or reviewed["state"] in ("pending", "running")
            or reviewed.get("sha", task["review_sha"]) != task["review_sha"]
        ):
            self.log(f"verdict of {task['id']} dropped: the reviewed task changed")
            return
        reviewed["local_review"] = record
        self.save(reviewed, "local_review")

    def _finish_review(self, task: Task, outcome: Outcome, record: dict[str, Any] | None) -> bool:
        """Settle a review task; False when the normal retry should run."""
        infra = bool(outcome.get("infra"))
        note = str(outcome.get("note", ""))
        if not outcome.get("ok"):
            if infra:
                gives_up = task.get("infra_failures", 0) + 1 >= INTERRUPT_CAP
            else:
                spent = task["attempts"] >= task["max_attempts"]
                gives_up = spent or bool(outcome.get("final")) or self._limit_block(task, outcome)
            if not gives_up:
                return False
            meta = {"model": task.get("review_model"), "sha": task.get("review_sha"), "time": now()}
            record = local_review.read_review("", meta) | {"error": note[:200]}
        if record is not None and not infra and task.get("review_sha"):
            self.store_local_review(task, record)
        task.update(state="done" if outcome.get("ok") else "cancelled", note=note[:300])
        self.save(task, task["state"], task["note"])
        return True

    def write_status(self) -> None:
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
Create tests/aiplatform/test_lr6_review_attempt.py with exactly this:
```python
# FILE tests/aiplatform/test_lr6_review_attempt.py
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
```
Leave out the `# FILE` line.

## Read only these
- `grep -n "local_review\|review_job\|"review"" scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
