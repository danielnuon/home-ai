"""Tests that the baseline check uses a folder the sandbox accepts."""

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from aiplatform.isolation.paths import DataRoot, inside_any


def _preflight(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tasks: Path, answer: tuple[bool, str]
) -> tuple[tuple[bool, str], list[Path]]:
    """Run the baseline check with this answer; returns its result and the mounted folders."""
    q = tq.Queue(tmp_path / "q")
    text = "---\nid: a\nchecks:\n  - ruff check a.py\n---\n"
    (q.root / "tasks" / "a.md").write_text(text)
    mounted: list[Path] = []

    def contained(_run: Any, folder: Path, *_rest: Any) -> tuple[bool, str]:
        mounted.append(folder)
        return answer

    monkeypatch.setitem(sys.modules, "run", SimpleNamespace(TASKS=tasks))
    monkeypatch.setattr(tq, "_base_sha", lambda _base: "a" * 40)
    monkeypatch.setattr(tq, "sh", lambda *_a, **_k: 0)
    monkeypatch.setattr(tq, "baseline_checks", lambda checks, _exists: checks)
    monkeypatch.setattr(tq, "attempt_spec", lambda _task, _q: q.root / "tasks" / "a.md")
    monkeypatch.setattr(tq, "run_contained", contained)
    result = tq.preflight({"id": "a", "class": "test"}, "origin/main", q, tmp_path / "log")
    return result, mounted


def test_the_sandbox_accepts_the_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The clone is mounted from the data folder's work/, which the Docker rules allow."""
    data = DataRoot(tmp_path / "data")
    tasks = data.work / "local-coder"
    for folder in (tasks, data.cache):
        folder.mkdir(parents=True)
    result, mounted = _preflight(monkeypatch, tmp_path, tasks, (True, "exit 0"))
    assert result == (True, "1 baseline checks passed")
    assert mounted == [tasks / "preflight-a"]
    assert inside_any(mounted[0] / "repo", data.allowed_mount_roots())


def test_the_folder_is_removed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Nothing is left behind, not even from an earlier run."""
    (tmp_path / "work" / "preflight-a" / "repo").mkdir(parents=True)
    _preflight(monkeypatch, tmp_path, tmp_path / "work", (True, "exit 0"))
    assert not (tmp_path / "work" / "preflight-a").exists()


def test_a_failing_check_blocks_the_task(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A check that ran and failed is the spec's fault."""
    result, _mounted = _preflight(monkeypatch, tmp_path, tmp_path / "work", (False, "exit 1"))
    assert result == (False, "check fails before any change: ruff check a.py (exit 1)")


@pytest.mark.parametrize("why", ["containment refused: made-up", "docker: made-up error", ""])
def test_a_sandbox_that_does_not_start_blocks_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, why: str
) -> None:
    """A check that never ran says nothing about the spec, so the attempt goes on."""
    result, _mounted = _preflight(monkeypatch, tmp_path, tmp_path / "work", (False, why))
    assert result == (True, f"baseline skipped: {why}")
