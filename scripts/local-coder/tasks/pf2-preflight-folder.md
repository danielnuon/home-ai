---
id: pf2-preflight-folder
kind: feature
risk: R2
priority: 0
steps: 30
minutes: 25
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_pf1_baseline_checks.py
  - tests/aiplatform/test_pf1f_baseline_fixes.py
  - tests/aiplatform/test_pf2_preflight_folder.py
checks:
  - python -m pytest -q tests/aiplatform/test_pf2_preflight_folder.py tests/aiplatform/test_pf1_baseline_checks.py tests/aiplatform/test_pf1f_baseline_fixes.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - sh -c "ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_pf1_baseline_checks.py tests/aiplatform/test_pf1f_baseline_fixes.py tests/aiplatform/test_pf2_preflight_folder.py"
  - sh -c "ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_pf1_baseline_checks.py tests/aiplatform/test_pf1f_baseline_fixes.py tests/aiplatform/test_pf2_preflight_folder.py"
  - sh -c "mypy --follow-imports=silent scripts/local-coder/task_queue.py"
---
# Queue: check the starting code in a folder the sandbox accepts

## Goal
Before a task's first attempt, `preflight` runs its checks on the unchanged code. It makes the clone in the queue's folder, but the sandbox mounts only folders inside the data folder's `work/` and `cache/`. So the check never runs, and the task is blocked as if its spec were wrong. Make the clone next to the task folders, and block a task only when a check really ran and failed. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """    Clones REPO into ``q.root / "preflight" / task["id"] / "repo"`` exactly like verify does
    (no hardlinks, no checkout, then a detached checkout of ``base``).  Runs each baseline
    check with ``run_contained``.  The first failure returns ``(False, note)``; all passing
    returns ``(True, "n baseline checks passed")``.  The preflight folder is removed in a
"""
new = """    Clones REPO into ``run.TASKS / "preflight-<id>" / "repo"`` exactly like verify does (no
    hardlinks, no checkout, then a detached checkout of ``base``): the sandbox mounts nothing
    from the queue's own folder.  Runs each baseline check with ``run_contained``.  The first
    failure returns ``(False, note)``; a check that could not start returns ``(True, "baseline
    skipped: ...")``, because that is not the spec's fault; all passing returns ``(True, "n
    baseline checks passed")``.  The preflight folder is removed in a
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    clone_dir = q.root / "preflight" / task["id"]
"""
new = """    clone_dir = run.TASKS / f"preflight-{task['id']}"
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            if not ok:
                return False, f"check fails before any change: {check} ({why})"
"""
new = """            if not ok and not why.startswith("exit "):
                return True, f"baseline skipped: {why}"
            if not ok:
                return False, f"check fails before any change: {check} ({why})"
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
Create tests/aiplatform/test_pf2_preflight_folder.py with exactly this:
```python
# FILE tests/aiplatform/test_pf2_preflight_folder.py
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
```
Leave out the `# FILE` line.

Two older tests expect the old folder. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_pf1_baseline_checks.py")
text = path.read_text()
old = """        "IMAGE": "fake-image",
"""
new = """        "IMAGE": "fake-image",
        "TASKS": Path("/nonexistent/work"),
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''return False, "lint error"'''
new = '''return False, "exit 1"'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            # The preflight folder should be gone
            assert not (q.root / "preflight" / "task-1").exists()
"""
new = """            # Nothing is made in the queue's own folder (test_pf2 covers the real one)
            assert not (q.root / "preflight").exists()
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```
And this one:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_pf1f_baseline_fixes.py")
text = path.read_text()
old = """def _setup_task_queue(monkeypatch: pytest.MonkeyPatch) -> Any:
"""
new = """def _setup_task_queue(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            "IMAGE": "fake-image",
"""
new = """            "IMAGE": "fake-image",
            "TASKS": tmp_path / "work",
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        expected_clone_dir = _root / "preflight" / task["id"]
"""
new = """        expected_clone_dir = tmp_path / "work" / "preflight-test-task"
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## Read only these
- `sed -n '/^def run_contained/,/^def _needs_preflight/p;/^def preflight/,/^def publish/p' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
