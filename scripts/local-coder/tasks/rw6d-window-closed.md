---
id: rw6d-window-closed
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [rw6a-window-steps]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_rw6d_window_closed.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw6d_window_closed.py tests/aiplatform/test_lr6a_review_run.py tests/aiplatform/test_lr6_review_attempt.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6d_window_closed.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6d_window_closed.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: a review cut off by the Owner is not a failed review

## Goal
When the Owner sends a message, the worker takes the reviewer model away and the review breaks off. That is not the reviewer's failure, so it must not be stored as an unreadable verdict. A usable verdict from a submitted run counts even when the window has closed since. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """    record = local_review.read_review(patch, meta)
    if record["verdict"] == "none":
"""
new = """    record = local_review.read_review(patch, meta)
    usable = result.get("exit_status") == "Submitted" and record["verdict"] != "none"
    if not usable and not shim.window_open([name for name, _repo in local_review.REVIEWERS]):
        raise AttemptFailed("the review window closed", infra=True)  # the Owner took the model
    if record["verdict"] == "none":
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_rw6d_window_closed.py with exactly this:
```python
# FILE tests/aiplatform/test_rw6d_window_closed.py
"""Tests that a review the Owner cut off does not count as a failed review."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform.test_lr2_read_review import _verdict_text, patch

SHA, BASE = "a" * 40, "b" * 40
GOOD = patch(_verdict_text("approve", [], []))


def _review(q: Any) -> dict[str, Any]:
    """The review task the queue makes for ``a``."""
    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review"}, None)
    task.update(reviews="a", review_sha=SHA, review_base=BASE, review_model="qwen3.6-27b")
    q.save(task, "queued")
    return task


def _run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str, status: str, still_open: bool
) -> tuple[Any, dict[str, Any]]:
    """One attempt that leaves this patch; returns the queue and the outcome."""
    q = tq.Queue(tmp_path / "q")
    task = tq.new_task("a", {}, None) | {"state": "review", "branch": "local/a", "sha": SHA}
    q.save(task, "review")
    (tmp_path / "patch.diff").write_text(text)
    result = {"task_dir": str(tmp_path), "minutes": 3, "exit_status": status}
    monkeypatch.setattr(tq, "run_agent", lambda *_a: (result, ""))
    monkeypatch.setattr(tq.shim, "window_open", lambda names: still_open and bool(names))
    outcome = tq.execute(q.claim(_review(q)), "origin/main", q)
    return q, outcome


@pytest.mark.parametrize(("text", "status"), [("", "Submitted"), (GOOD, "LimitsExceeded")])
def test_a_closed_window_is_not_the_reviewers_fault(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str, status: str
) -> None:
    """The review is tried again another time, and nothing is stored."""
    q, outcome = _run(monkeypatch, tmp_path, text, status, still_open=False)
    assert (outcome["ok"], outcome["infra"]) == (False, True)
    assert outcome["note"] == "the review window closed"
    q.finish(q.load("rv-a"), outcome)
    assert q.load("rv-a")["state"] == "pending"
    assert "local_review" not in q.load("a")


def test_an_open_window_leaves_the_fault_with_the_reviewer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No verdict while the model was there is a failed try, with advice."""
    _q, outcome = _run(monkeypatch, tmp_path, "", "Submitted", still_open=True)
    assert (outcome["infra"], "review/verdict.md" in outcome["feedback"]) == (False, True)


@pytest.mark.parametrize("still_open", [True, False])
def test_a_finished_review_counts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, still_open: bool
) -> None:
    """A usable verdict from a finished run is kept whatever the window does."""
    _q, outcome = _run(monkeypatch, tmp_path, GOOD, "Submitted", still_open)
    assert (outcome["ok"], outcome["note"]) == (True, "advisory: approve")
```
Leave out the `# FILE` line.

## Read only these
- `grep -n '^def \|^class \|    def ' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
