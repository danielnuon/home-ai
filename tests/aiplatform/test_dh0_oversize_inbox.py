"""Tests for refusing a grossly oversized spec before consuming an attempt."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import task_queue


def _make_spec(task_id: str, goal: str) -> str:
    """Build a valid public task spec with the given id and goal text."""
    lines = [
        "---",
        f"id: {task_id}",
        "data_class: public",
        "allowed_paths: [tests/test_dh0_example.py]",
        "checks: [echo ok]",
        "---",
        f"# {task_id}",
        "",
        "## Goal",
        goal,
    ]
    return "\n".join(lines) + "\n"


def test_oversize_inbox_task_is_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An oversized goal (85000 chars on one line) is blocked with a prompt budget note."""
    monkeypatch.setattr(task_queue, "REPO", tmp_path / "repo")
    q = task_queue.Queue(tmp_path)

    big = "x" * 85000
    task_id = "dh0-oversize-test"
    spec = _make_spec(task_id, big)
    (q.root / "inbox" / f"{task_id}.md").write_text(spec)

    q.ingest()

    task = q.load(task_id)
    assert task["state"] == "blocked"
    assert task["attempts"] == 0
    assert "prompt budget" in task["note"]
    assert big not in task["note"]


def test_short_inbox_task_stays_pending(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A short independent public task remains pending and eligible."""
    monkeypatch.setattr(task_queue, "REPO", tmp_path / "repo")
    q = task_queue.Queue(tmp_path)

    task_id = "dh0-short-test"
    spec = _make_spec(task_id, "A short goal line.")
    (q.root / "inbox" / f"{task_id}.md").write_text(spec)

    q.ingest()

    task = q.load(task_id)
    assert task["state"] == "pending"
    assert task["attempts"] == 0
    eligible = q.eligible()
    assert any(t["id"] == task_id for t in eligible)
