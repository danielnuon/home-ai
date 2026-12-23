---
id: sf1-review-fields
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_sf1_review_fields.py
  - tests/aiplatform/test_local_queue_draft_jobs.py
checks:
  - python -m pytest -q tests/aiplatform/test_sf1_review_fields.py tests/aiplatform/test_local_queue_draft_jobs.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_pc1_public_push_only.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_sf1_review_fields.py tests/aiplatform/test_local_queue_draft_jobs.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_sf1_review_fields.py tests/aiplatform/test_local_queue_draft_jobs.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: record each branch's commit and risk

## Goal
The reviewer and the integrator need the exact commit and the risk of every branch that waits for review. The queue stores neither. In scripts/local-coder/task_queue.py, read the commit from the mini's own repo after the push, never from the clone that ran the tests, and store both on the task. A new commit ends an earlier approval. The queue itself approves nothing. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """    where = _publish_or_fail(task, result, log)
    return {"ok": True, "branch": where, "note": note}
"""
new = """    where = _publish_or_fail(task, result, log)
    risk = risk_of((q.root / "tasks" / f"{task['id']}.md").read_text())
    sha = published_commit(where)
    return {"ok": True, "branch": where, "sha": sha, "risk": risk, "note": note}
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """class AttemptFailed(Exception):
"""
new = '''def published_commit(branch: str) -> str:
    """The commit ``branch`` points to in the mini's own repo.

    Read there, never from the clone that ran the tests: the queue has just pushed it.

    Args:
        branch: The branch :func:`publish` pushed, ``local/<id>``.

    Returns:
        The full commit id.

    Raises:
        AttemptFailed: Git gave no full commit id; the attempt is tried again later.
    """
    cmd = ["git", "-C", str(REPO), "rev-parse", "--verify", f"refs/heads/{branch}"]
    done = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
    sha = done.stdout.strip()
    if done.returncode or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise AttemptFailed("failed: rev-parse", infra=True)
    return sha


def risk_of(spec: str) -> str:
    """The risk a spec's front matter names: ``R0``, ``R1`` or ``R2``; anything else is ``R1``."""
    risk = parse_front(spec).get("risk")
    return risk if risk in ("R0", "R1", "R2") else "R1"


class AttemptFailed(Exception):
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            task.update(state="review", branch=outcome["branch"], note=outcome.get("note", ""))
"""
new = """            task.update(state="review", branch=outcome["branch"], note=outcome.get("note", ""))
            task.update({k: outcome[k] for k in ("sha", "risk") if k in outcome})
            task.pop("review", None)  # an approval was for the commit before this one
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
Create tests/aiplatform/test_sf1_review_fields.py with exactly this:
```python
# FILE tests/aiplatform/test_sf1_review_fields.py
"""Tests that the queue records each finished branch's commit and risk."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import integrator
import task_queue as tq

SHA = "a" * 40


def _git(monkeypatch: pytest.MonkeyPatch, code: int, out: str) -> list[list[str]]:
    """Replace every command with one answer; returns the commands that ran."""
    calls: list[list[str]] = []

    def fake(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, code, stdout=out, stderr="")

    monkeypatch.setattr(tq.subprocess, "run", fake)
    return calls


def _queue(tmp_path: Path, line: str = "") -> Any:
    """A queue with one task ``a``."""
    q = tq.Queue(tmp_path / "q")
    text = f"---\nid: a\ndata_class: public\n{line}---\n# A task\n\nBody.\n"
    (q.root / "inbox" / "a.md").write_text(text)
    q.ingest()
    return q


def _status(q: Any) -> list[dict[str, Any]]:
    """The tasks in the status file."""
    q.write_status()
    tasks: list[dict[str, Any]] = json.loads((q.root / "status.json").read_text())["tasks"]
    return tasks


def _done(sha: str = SHA, risk: str = "R0") -> dict[str, Any]:
    """A successful outcome."""
    return {"ok": True, "branch": "local/a", "sha": sha, "risk": risk, "note": "fine"}


def test_the_commit_is_read_from_the_queues_own_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    """The id comes from the branch in the mini's repo, without its line break."""
    calls = _git(monkeypatch, 0, SHA + "\n")
    assert tq.published_commit("local/a") == SHA
    ref = "refs/heads/local/a"
    assert calls == [["git", "-C", str(tq.REPO), "rev-parse", "--verify", ref]]


@pytest.mark.parametrize(("code", "out"), [(1, SHA), (0, ""), (0, "a" * 39), (0, "A" * 40)])
def test_a_commit_that_cannot_be_read(monkeypatch: pytest.MonkeyPatch, code: int, out: str) -> None:
    """Without a full commit id the attempt fails and is tried again later."""
    _git(monkeypatch, code, out)
    with pytest.raises(tq.AttemptFailed) as failed:
        tq.published_commit("local/a")
    assert failed.value.infra is True


@pytest.mark.parametrize(
    ("line", "risk"),
    [("risk: R0\n", "R0"), ("risk: R2\n", "R2"), ("risk: low\n", "R1"), ("", "R1")],
)
def test_risk_of(line: str, risk: str) -> None:
    """A known risk is kept, and anything else counts as R1."""
    assert tq.risk_of(f"---\nid: a\n{line}---\n# A task\n") == risk


def test_a_finished_branch_carries_its_commit_and_risk(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The outcome of a good attempt has the pushed commit and the spec's risk."""
    q = _queue(tmp_path, "risk: R2\n")
    result = {"exit_status": "Submitted", "files_touched": ["x.py"]}
    monkeypatch.setattr(tq, "sh", lambda *_a, **_k: 0)
    monkeypatch.setattr(tq, "_preflight_or_fail", lambda *_a: None)
    monkeypatch.setattr(tq, "run_agent", lambda *_a: (result, ""))
    monkeypatch.setattr(tq, "verify", lambda *_a: (True, "1 checks passed"))
    monkeypatch.setattr(tq, "publish", lambda *_a: (True, "local/a"))
    monkeypatch.setattr(tq, "published_commit", lambda branch: {"local/a": SHA}[branch])
    outcome = tq.attempt(q.load("a"), "origin/main", q, tmp_path / "log", {})
    assert outcome == {**_done(risk="R2"), "note": "1 checks passed"}


def test_finish_stores_them_and_approves_nothing(tmp_path: Path) -> None:
    """The status file has the commit and the risk, and no approval."""
    q = _queue(tmp_path)
    q.finish(q.claim(q.load("a")), _done())
    (row,) = _status(q)
    assert (row["state"], row["sha"], row["risk"]) == ("review", SHA, "R0")
    assert "review" not in row


def test_a_new_commit_ends_an_earlier_approval(tmp_path: Path) -> None:
    """A second good attempt replaces the commit and removes the approval of the first."""
    q = _queue(tmp_path)
    q.finish(q.claim(q.load("a")), _done())
    task = q.load("a")
    task["review"] = "approve"
    q.finish(q.claim(task), _done(sha="b" * 40))
    (row,) = _status(q)
    assert row["sha"] == "b" * 40
    assert "review" not in row


def test_a_failed_attempt_keeps_the_earlier_commit(tmp_path: Path) -> None:
    """A failure after a success changes neither the commit nor the risk."""
    q = _queue(tmp_path)
    q.finish(q.claim(q.load("a")), _done())
    q.finish(q.claim(q.load("a")), {"ok": False, "note": "made-up failure"})
    (row,) = _status(q)
    assert (row["sha"], row["risk"]) == (SHA, "R0")


def test_the_integrator_takes_only_an_approved_task(tmp_path: Path) -> None:
    """The integrator finds nothing until a reviewer approves the task."""
    q = _queue(tmp_path)
    q.finish(q.claim(q.load("a")), _done())
    assert integrator.ready(_status(q)) == []
    task = q.load("a")
    task["review"] = "approve"
    q.save(task, "approved")
    (ready,) = integrator.ready(_status(q))
    assert (ready.id, ready.branch, ready.sha, ready.risk) == ("a", "local/a", SHA, "R0")
```
Leave out the `# FILE` line.

The attempt test in tests/aiplatform/test_local_queue_draft_jobs.py must not start git either. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_local_queue_draft_jobs.py")
text = path.read_text()
old = """            unittest.mock.patch.object(tq, "publish", return_value=(True, "local/a")),
        ):
"""
new = """            unittest.mock.patch.object(tq, "publish", return_value=(True, "local/a")),
            unittest.mock.patch.object(tq, "published_commit", return_value="a" * 40),
        ):
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## Read only these
- `sed -n '/^def _publish_or_fail/,/^class AttemptFailed/p' scripts/local-coder/task_queue.py`
- `grep -n '_publish_or_fail\|state="review"' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
