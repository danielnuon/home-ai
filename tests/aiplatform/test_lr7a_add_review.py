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
