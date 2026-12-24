---
id: lr6a-review-run
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
gates: [done:ty1-queue-types, done:lr4c-report-real-tasks, done:lr5-review-model, done:lr5c-review-diff, done:sf1-review-fields, done:lt1-limit-policy]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr6a_review_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr6a_review_run.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_local_queue_metrics.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6a_review_run.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6a_review_run.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: run a review and read its verdict

## Goal
Teach scripts/local-coder/task_queue.py to run a task whose `job` is `review`. The verdict is advisory: it never sets `review`, and nothing of a review is checked out, committed, pushed or merged. The verdict is read from the patch, never from the file itself, which could be a link. `Queue.finish` stays as it is: lr6-review-attempt stores the verdict. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """import occupancy
"""
new = """import local_review
import occupancy
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """import review_fix
"""
new = """import review_fix
import review_job
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """JOBS = ("code", "draft", "triage", "summarize")
"""
new = """JOBS = ("code", "draft", "triage", "summarize", "review")
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    with log.open("a") as out:
        out.write(f"$ {' '.join(cmd)}\\n")
    proc = subprocess.Popen(
"""
new = """    if task.get("job") == "review":  # run.py writes the diff between the two commits
        cmd += ["--review-model", task["review_model"], "--review-base", task["review_base"]]
    with log.open("a") as out:
        out.write(f"$ {' '.join(cmd)}\\n")
    proc = subprocess.Popen(
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''    """Copy the attempt's timeline into Brain's export; a failure is logged, never raised."""
'''
new = '''    """Copy the attempt's timeline into Brain's export; a failure is logged, never raised."""
    if task.get("job") == "review":  # Brain shows no reviews
        return
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''def attempt(task: Task, base: str, q: Queue, log: Path, brief: dict[str, Any]) -> Outcome:
    """Agent run, independent checks, branch push; raises AttemptFailed on any failure."""
'''
new = '''def review_attempt(task: Task, q: Queue, log: Path, brief: dict[str, Any]) -> Outcome:
    """Run the advisory reviewer on one commit and read its verdict from the patch.

    Nothing of a review is checked out, committed or pushed.

    Args:
        task: The review task, made by ``Queue.add_review``.
        q: The queue.
        log: The attempt's log file.
        brief: Gets the run's numbers, also when the attempt fails.

    Returns:
        The outcome, with the verdict's record as ``local_review``.

    Raises:
        AttemptFailed: The queue did not make this review, or the run gave no usable verdict.
    """
    sha, model = task.get("review_sha"), task.get("review_model")
    made_here = all((task.get("reviews"), sha, model, task.get("review_base")))
    if not made_here or task.get("data_class") != "public":
        raise AttemptFailed("not a review the queue made", final=True)
    result, output = run_agent(task, str(sha), log, q)
    if result is None:
        raise AttemptFailed("run.py gave no result: " + output[-200:], infra=True)
    keys = ("exit_status", "steps", "minutes", "task_dir", "model", "usage")
    brief.update({k: result.get(k) for k in keys})
    try:
        patch = (Path(result["task_dir"]) / "patch.diff").read_text(errors="replace")
    except OSError:
        raise AttemptFailed("the review left no patch", infra=True) from None
    meta = {"model": model, "sha": sha, "time": now(), "minutes": result.get("minutes")}
    record = local_review.read_review(patch, meta)
    if record["verdict"] == "none":
        advice = f"Write {review_job.VERDICT_PATH} exactly in the answer format, then submit."
        raise AttemptFailed(f"no usable verdict: {record['error']}", feedback=advice)
    note = f"advisory: {record['verdict']}"
    return {"ok": True, "branch": None, "note": note, "local_review": record}


def attempt(task: Task, base: str, q: Queue, log: Path, brief: dict[str, Any]) -> Outcome:
    """Agent run, independent checks, branch push; raises AttemptFailed on any failure."""
    if task.get("job") == "review":
        return review_attempt(task, q, log, brief)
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
Create tests/aiplatform/test_lr6a_review_run.py with exactly this:
```python
# FILE tests/aiplatform/test_lr6a_review_run.py
"""Tests that the queue runs a review and reads its verdict, and publishes nothing."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform.test_lr2_read_review import _verdict_text, patch

SHA, BASE = "a" * 40, "b" * 40
BAD = {"file": "x.py", "line": 1, "severity": "blocking", "why": "made-up fault"}


def _review(q: Any) -> dict[str, Any]:
    """The review task the queue makes for ``a``."""
    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review"}, None)
    task.update(reviews="a", review_sha=SHA, review_base=BASE, review_model="qwen3.6-27b")
    q.save(task, "queued")
    return task


def _agent(monkeypatch: pytest.MonkeyPatch, folder: Path, text: str | None) -> list[str]:
    """A made-up run that leaves this patch; returns the commits it ran on."""
    bases: list[str] = []

    def fake(_task: Any, base: str, *_rest: Any) -> tuple[dict[str, Any], str]:
        bases.append(base)
        if text is not None:
            (folder / "patch.diff").write_text(text)
        return {"task_dir": str(folder), "minutes": 3, "exit_status": "Submitted"}, ""

    monkeypatch.setattr(tq, "run_agent", fake)
    monkeypatch.setattr(tq.shim, "window_open", lambda _names: True)
    return bases


def test_a_verdict_is_read_from_the_patch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The reviewer runs on the reviewed commit, and nothing is published."""
    q = tq.Queue(tmp_path / "q")
    bases = _agent(monkeypatch, tmp_path, patch(_verdict_text("changes", [BAD], [])))
    monkeypatch.setattr(tq, "publish", lambda *_a: pytest.fail("a review was published"))
    brief: dict[str, Any] = {}
    outcome = tq.attempt(_review(q), "origin/main", q, tmp_path / "log", brief)
    assert bases == [SHA]
    assert (outcome["ok"], outcome["branch"], outcome["note"]) == (True, None, "advisory: changes")
    record = outcome["local_review"]
    assert (record["blocks"], record["sha"], record["minutes"]) == (True, SHA, 3)
    assert record["model"] == "qwen3.6-27b"
    assert (brief["minutes"], brief["exit_status"]) == (3, "Submitted")


@pytest.mark.parametrize("text", ["", "not a patch", patch("no verdict here")])
def test_no_usable_verdict_is_tried_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str
) -> None:
    """A run without a verdict fails with advice for the retry."""
    q = tq.Queue(tmp_path / "q")
    _agent(monkeypatch, tmp_path, text)
    with pytest.raises(tq.AttemptFailed, match=r"^no usable verdict: ") as failed:
        tq.review_attempt(_review(q), q, tmp_path / "log", {})
    assert "review/verdict.md" in failed.value.feedback
    assert (failed.value.infra, failed.value.final) == (False, False)


def test_a_run_that_left_nothing_is_not_the_reviewers_fault(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No result and no patch both count as trouble outside the task."""
    q = tq.Queue(tmp_path / "q")
    _agent(monkeypatch, tmp_path, None)
    with pytest.raises(tq.AttemptFailed, match="left no patch") as failed:
        tq.review_attempt(_review(q), q, tmp_path / "log", {})
    assert failed.value.infra is True
    monkeypatch.setattr(tq, "run_agent", lambda *_a: (None, "boom"))
    with pytest.raises(tq.AttemptFailed, match="boom") as failed:
        tq.review_attempt(_review(q), q, tmp_path / "log", {})
    assert failed.value.infra is True


@pytest.mark.parametrize(
    "change",
    [
        {"reviews": None},
        {"review_sha": None},
        {"review_base": None},
        {"review_model": None},
        {"data_class": "internal"},
    ],
)
def test_only_the_queues_own_reviews_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, change: dict[str, Any]
) -> None:
    """A spec dropped in the inbox cannot start a review, and a private task gets none."""
    q = tq.Queue(tmp_path / "q")
    bases = _agent(monkeypatch, tmp_path, "")
    with pytest.raises(tq.AttemptFailed) as failed:
        tq.review_attempt(_review(q) | change, q, tmp_path / "log", {})
    assert failed.value.final is True
    assert bases == []


@pytest.mark.parametrize("job", ["review", "code"])
def test_only_a_review_names_a_model_and_a_base(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, job: str
) -> None:
    """The command names both for a review only, and a review's timeline is not exported."""
    q = tq.Queue(tmp_path / "q")
    task = _review(q) | {"job": job}
    commands: list[list[str]] = []
    shared: list[str] = []

    class Proc:
        """A made-up process."""

        pid = 1

        def __init__(self, cmd: list[str], **_kw: object) -> None:
            commands.append(cmd)

    monkeypatch.setattr(tq.subprocess, "Popen", Proc)
    monkeypatch.setattr(tq, "attempt_spec", lambda *_a: tmp_path / "spec.md")
    monkeypatch.setattr(tq, "wait_exporting", lambda *_a: "{}")
    monkeypatch.setattr(tq.run_export, "export_run", lambda *_a, **_k: shared.append("a"))
    tq.run_agent(task, SHA, tmp_path / "log", q)
    extra = ["--review-model", "qwen3.6-27b", "--review-base", BASE]
    assert (commands[0][-4:] == extra) is (job == "review")
    assert ("--review-model" in commands[0]) is (job == "review")
    assert shared == ([] if job == "review" else ["a"])
```
Leave out the `# FILE` line.

## Read only these
- `grep -n "local_review\|review_job\|"review"" scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
