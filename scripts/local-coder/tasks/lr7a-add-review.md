---
id: lr7a-add-review
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [lr6-review-attempt]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr7a_add_review.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr7a_add_review.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7a_add_review.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7a_add_review.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: make the review task for one branch

## Goal
Give scripts/local-coder/task_queue.py what it needs to make a review task `rv-<id>` for a finished code task. Nothing calls it yet. A branch that cannot be reviewed gets a record saying why, so it is not tried again every minute. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """    def write_status(self) -> None:
"""
new = '''    def add_review(self, task_id: str, loaded: list[str]) -> None:
        """Queue an advisory review of a finished task's branch, if a loaded model may do it.

        Args:
            task_id: The finished code task.
            loaded: Names of the models the worker holds now.
        """
        task = self.load(task_id)
        model = local_review.pick_reviewer(loaded, local_review.coder_of(task))
        if model is None:
            return
        sha = task.get("sha")
        try:
            commit, base = branch_commits(task_id, sha)
            text = (self.root / "tasks" / f"{task_id}.md").read_text()
            body = re.sub(r"\\A---\\n.*?\\n---\\n", "", text, count=1, flags=re.DOTALL)
            spec = review_job.review_spec(task_id, base, task["title"], body, task["note"])
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            meta = {"model": model, "sha": sha, "time": now()}
            task["local_review"] = local_review.read_review("", meta) | {"error": str(err)[:200]}
            self.save(task, "local_review")
            return
        rid = review_job.review_id(task_id)
        (self.root / "tasks" / f"{rid}.md").write_text(spec)
        review = new_task(rid, parse_front(spec), self._maybe_load(rid))
        # No dependency: the reviewed task may be merged before the review runs.
        review.update(title=f"Review {task_id}", depends_on=[], reviews=task_id)
        review.update(review_sha=commit, review_base=base, review_model=model)
        self.save(review, "queued")

    def write_status(self) -> None:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def risk_of(spec: str) -> str:
"""
new = '''def branch_commits(task_id: str, recorded: str | None) -> tuple[str, str]:
    """The commit of a task's branch in the mini's own repo, and its parent.

    Every queue branch is exactly one commit on its base, so the parent is the base.

    Args:
        task_id: The finished code task.
        recorded: The commit the queue stored for it, if any.

    Returns:
        The branch's commit and its base.

    Raises:
        ValueError: Git gave no full commit id, or the branch is not at the recorded commit.
    """
    found = []
    for ref in (f"refs/heads/local/{task_id}", f"refs/heads/local/{task_id}^"):
        cmd = ["git", "-C", str(REPO), "rev-parse", "--verify", "-q", ref + "^{commit}"]
        done = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
        if done.returncode or not re.fullmatch(r"[0-9a-f]{40}", done.stdout.strip()):
            raise ValueError("the branch is not in the mini's repo")
        found.append(done.stdout.strip())
    if recorded not in (None, found[0]):
        raise ValueError("the branch is not at the recorded commit")
    return found[0], found[1]


def risk_of(spec: str) -> str:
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
Create tests/aiplatform/test_lr7a_add_review.py with exactly this:
```python
# FILE tests/aiplatform/test_lr7a_add_review.py
"""Tests that the queue can make a review task for one finished branch."""

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review
import task_queue as tq

SHA, BASE = "a" * 40, "b" * 40


def _queue(tmp_path: Path) -> Any:
    """A queue with the finished code task ``a``."""
    q = tq.Queue(tmp_path / "q")
    text = "---\nid: a\ndata_class: public\n---\n# A task\n\nMade-up body.\n"
    (q.root / "inbox" / "a.md").write_text(text)
    q.ingest()
    task = q.load("a")
    task.update(state="review", branch="local/a", sha=SHA, note="4 checks passed")
    q.save(task, "review")
    return q


def test_a_review_task_is_made(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """It is ready to run, names both commits, and leaves the reviewed task alone."""
    q = _queue(tmp_path)
    before = q.load("a")
    monkeypatch.setattr(tq, "branch_commits", lambda _id, sha: (sha, BASE))
    q.add_review("a", ["qwen3.6-27b"])
    task = q.load("rv-a")
    assert (task["job"], task["data_class"], task["title"]) == ("review", "public", "Review a")
    assert (task["reviews"], task["depends_on"]) == ("a", [])
    assert (task["review_sha"], task["review_base"]) == (SHA, BASE)
    assert task["review_model"] == "qwen3.6-27b"
    assert [t["id"] for t in q.eligible()] == ["rv-a"]
    text = (q.root / "tasks" / "rv-a.md").read_text()
    assert "Made-up body." in text and BASE in text and "4 checks passed" in text
    assert "data_class: public\n---\n# A task" not in text
    assert q.load("a") == before


def test_no_reviewer_no_review(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """With only other models loaded nothing happens, and git is not asked."""
    q = _queue(tmp_path)
    monkeypatch.setattr(tq, "branch_commits", lambda *_a: pytest.fail("git was asked"))
    q.add_review("a", ["some-other-model"])
    assert [t["id"] for t in q.tasks()] == ["a"]


@pytest.mark.parametrize(
    "fault", [ValueError("made-up fault"), subprocess.TimeoutExpired("git", 60), OSError("gone")]
)
def test_a_branch_that_cannot_be_reviewed_is_tried_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fault: Exception
) -> None:
    """The reason is stored on the task, so it is not offered again every minute."""
    q = _queue(tmp_path)

    def commits(_id: str, _sha: str) -> tuple[str, str]:
        raise fault

    monkeypatch.setattr(tq, "branch_commits", commits)
    assert local_review.candidates(q.tasks(), {}) == ["a"]
    q.add_review("a", ["qwen3.6-27b"])
    record = q.load("a")["local_review"]
    assert (record["verdict"], record["sha"]) == ("none", SHA)
    assert record["error"] and len(record["error"]) <= 200
    assert [t["id"] for t in q.tasks()] == ["a"]
    assert local_review.candidates(q.tasks(), {}) == []


def _git(monkeypatch: pytest.MonkeyPatch, code: int, outs: list[str]) -> list[str]:
    """Answer git with these outputs in turn; returns what was asked for."""
    asked: list[str] = []

    def fake(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        assert cmd[:-1] == ["git", "-C", str(tq.REPO), "rev-parse", "--verify", "-q"]
        asked.append(cmd[-1])
        return subprocess.CompletedProcess(cmd, code, stdout=outs[len(asked) - 1], stderr="")

    monkeypatch.setattr(tq.subprocess, "run", fake)
    return asked


def test_branch_commits_are_the_branch_and_its_parent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every queue branch is one commit on its base, so the parent is the base."""
    asked = _git(monkeypatch, 0, [SHA + "\n", BASE + "\n"])
    assert tq.branch_commits("a", SHA) == (SHA, BASE)
    assert asked == ["refs/heads/local/a^{commit}", "refs/heads/local/a^^{commit}"]


@pytest.mark.parametrize(("code", "out"), [(1, SHA), (0, "a" * 39), (0, "")])
def test_branch_commits_need_full_ids(monkeypatch: pytest.MonkeyPatch, code: int, out: str) -> None:
    """A missing branch or a short id is an error."""
    _git(monkeypatch, code, [out, out])
    with pytest.raises(ValueError, match="not in the mini's repo"):
        tq.branch_commits("a", None)


def test_a_branch_that_moved_is_not_reviewed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The stored commit must be the branch's; an older task without one is accepted."""
    outs = [SHA, BASE]
    _git(monkeypatch, 0, outs)
    with pytest.raises(ValueError, match="not at the recorded commit"):
        tq.branch_commits("a", "c" * 40)
    _git(monkeypatch, 0, outs)
    assert tq.branch_commits("a", None) == (SHA, BASE)
```
Leave out the `# FILE` line.

## Read only these
- `grep -n "local_review\|review_job\|"review"" scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
