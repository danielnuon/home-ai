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
