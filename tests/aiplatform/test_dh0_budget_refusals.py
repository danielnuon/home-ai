"""Tests for refusing specs that would exceed the prompt budget."""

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
        "",
        "## Read only these",
    ]
    return "\n".join(lines) + "\n"


def _blocked_check(
    task_id: str, spec: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Add a spec and assert it is blocked with a prompt budget note."""
    monkeypatch.setattr(task_queue, "REPO", tmp_path / "repo")
    q = task_queue.Queue(tmp_path)
    q._budget_source = type("", (), {"raising": False})()
    q.add_work("work-a", task_id, spec)
    task = q.load(task_id)
    assert task["state"] == "blocked"
    assert task["attempts"] == 0
    assert "prompt budget" in task["note"]


def test_oversize_goal_is_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An oversized goal (85000 chars) is blocked with a prompt budget note."""
    task_id = "dh0-budget-oversize"
    spec = _make_spec(task_id, "x" * 85000)
    _blocked_check(task_id, spec, tmp_path, monkeypatch)


def test_unsafe_sed_command_is_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A spec with an unsafe sed command accessing ../private.txt is blocked."""
    task_id = "dh0-budget-unsafe"
    spec = _make_spec(task_id, "A normal goal.")
    spec = spec.replace(
        "## Read only these\n",
        "## Read only these\n- `sed -n 1,2p ../private.txt`\n",
    )
    _blocked_check(task_id, spec, tmp_path, monkeypatch)


def test_private_file_read_is_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A spec that reads a private file (loader raises OSError) is blocked."""
    task_id = "dh0-budget-private"
    spec = _make_spec(task_id, "A normal goal.")
    spec = spec.replace(
        "## Read only these\n",
        "## Read only these\n- `sed -n 350,407p src/example.py`\n",
    )
    _blocked_check(task_id, spec, tmp_path, monkeypatch)


def test_queue_accepts_tiny_task_after_refusals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The queue still accepts a normal tiny task after refusing oversized ones."""
    monkeypatch.setattr(task_queue, "REPO", tmp_path / "repo")
    q = task_queue.Queue(tmp_path)
    q._budget_source = type("", (), {"raising": False})()
    task_id = "dh0-budget-normal"
    spec = _make_spec(task_id, "A tiny goal.")
    q.add_work("work-a", task_id, spec)
    task = q.load(task_id)
    assert task["state"] == "queued"
