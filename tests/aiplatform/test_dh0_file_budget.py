"""Tests for blocking oversized source excerpts before consuming an attempt."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import task_queue


def _make_spec(task_id: str, goal: str, reads: list[str]) -> str:
    """Build a valid public task spec with the given id, goal and read commands."""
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
    for cmd in reads:
        lines.append(f"- `{cmd}`")
    return "\n".join(lines) + "\n"


def test_two_read_inbox_is_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A spec with two sed reads of a large source is blocked with a prompt budget note."""
    monkeypatch.setattr(task_queue, "REPO", tmp_path / "repo")
    q = task_queue.Queue(tmp_path)

    def src_for(path: str) -> str | None:
        if path == "src/public.py":
            return "x" * 41000 + "\nshort\n"
        return None

    monkeypatch.setattr(q, "_budget_source", src_for)

    task_id = "dh0-file-budget-inbox"
    reads = ["sed -n 1,1p src/public.py", "sed -n 1,1p src/public.py"]
    spec = _make_spec(task_id, "A goal.", reads)
    (q.root / "inbox" / f"{task_id}.md").write_text(spec)

    q.ingest()

    task = q.load(task_id)
    assert task["state"] == "blocked"
    assert task["attempts"] == 0
    assert "prompt budget" in task["note"]
    assert "x" * 100 not in task["note"]


def test_two_read_add_work_is_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A spec with two sed reads sent via add_work is blocked with a prompt budget note."""
    monkeypatch.setattr(task_queue, "REPO", tmp_path / "repo")
    q = task_queue.Queue(tmp_path)

    def src_for(path: str) -> str | None:
        if path == "src/public.py":
            return "x" * 41000 + "\nshort\n"
        return None

    monkeypatch.setattr(q, "_budget_source", src_for)

    task_id = "dh0-file-budget-add"
    reads = ["sed -n 1,1p src/public.py", "sed -n 1,1p src/public.py"]
    spec = _make_spec(task_id, "A goal.", reads)

    q.add_work("test-item", task_id, spec)

    task = q.load(task_id)
    assert task["state"] == "blocked"
    assert task["attempts"] == 0
    assert "prompt budget" in task["note"]
    assert "x" * 100 not in task["note"]


def test_missing_dependency_stays_pending(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A spec with a missing dependency file stays pending with no guesses."""
    monkeypatch.setattr(task_queue, "REPO", tmp_path / "repo")
    q = task_queue.Queue(tmp_path)

    task_id = "dh0-missing-dep"
    reads = ["sed -n 1,1p src/public.py"]
    spec = _make_spec(task_id, "A goal.", reads)
    # Add a dependency on a file that will not exist
    spec_lines = spec.split("\n")
    spec_lines.insert(3, "depends_on: [nonexistent-dep]")
    spec = "\n".join(spec_lines) + "\n"
    (q.root / "inbox" / f"{task_id}.md").write_text(spec)

    q.ingest()

    task = q.load(task_id)
    assert task["state"] == "pending"
    assert task["attempts"] == 0
