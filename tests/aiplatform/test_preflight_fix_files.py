"""Tests that preflight baseline checks handle specific file paths and kinds."""

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq


def _preflight(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    tasks: Path,
    checks: list[str],
    kind: str,
    created_files: list[str],
) -> tuple[tuple[bool, str], list[str]]:
    """Set up preflight with the given checks and kind; returns (result, recorded_calls)."""
    q = tq.Queue(tmp_path / "q")
    allowed_paths = ["src/wrong.py"]
    lines: list[str] = [
        "---",
        "id: a",
        f"kind: {kind}",
        f"allowed_paths: [{', '.join(repr(p) for p in allowed_paths)}]",
        "checks:",
    ]
    for check in checks:
        lines.append(f"  - {check}")
    lines.append("---")
    (q.root / "tasks" / "a.md").write_text("\n".join(lines) + "\n")

    recorded_calls: list[str] = []
    clone_dir_path: Path | None = None

    def fake_sh(cmd: list[str], log: Path, *args: Any, **kwargs: Any) -> int:
        nonlocal clone_dir_path
        if cmd[0] == "git" and cmd[1] == "clone":
            clone_dir_path = Path(cmd[-1])
            clone_dir_path.mkdir(parents=True, exist_ok=True)
            for f in created_files:
                (clone_dir_path / f).parent.mkdir(parents=True, exist_ok=True)
                (clone_dir_path / f).touch()
        return 0

    def contained(_run: Any, folder: Path, *_rest: Any) -> tuple[bool, str]:
        recorded_calls.append(_rest[1])
        return (False, "exit 1")

    monkeypatch.setitem(sys.modules, "run", SimpleNamespace(TASKS=tasks))
    monkeypatch.setattr(tq, "_base_sha", lambda _base: "a" * 40)
    monkeypatch.setattr(tq, "sh", fake_sh)
    monkeypatch.setattr(tq, "attempt_spec", lambda _task, _q: q.root / "tasks" / "a.md")
    monkeypatch.setattr(tq, "run_contained", contained)
    result = tq.preflight({"id": "a", "class": kind}, "origin/main", q, tmp_path / "log")
    return result, recorded_calls


def test_fix_pydoclint_wrong_returns_true(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """kind fix with pydoclint src/wrong.py must run no initial lint and return True."""
    data = tmp_path / "data"
    tasks = data / "work" / "local-coder"
    tasks.mkdir(parents=True)
    result, recorded = _preflight(
        monkeypatch, tmp_path, tasks, ["pydoclint src/wrong.py"], "fix", ["src/wrong.py"]
    )
    assert result == (True, "1 baseline checks passed")
    assert recorded == ["pydoclint src/wrong.py"]


def test_fix_ruff_wrong_returns_true(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """kind fix with ruff check src/wrong.py must run no initial lint and return True."""
    data = tmp_path / "data"
    tasks = data / "work" / "local-coder"
    tasks.mkdir(parents=True)
    result, recorded = _preflight(
        monkeypatch, tmp_path, tasks, ["ruff check src/wrong.py"], "fix", ["src/wrong.py"]
    )
    assert result == (True, "1 baseline checks passed")
    assert recorded == ["ruff check src/wrong.py"]


def test_feature_pydoclint_wrong_returns_false(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """kind feature with pydoclint src/wrong.py must still record the call and return False."""
    data = tmp_path / "data"
    tasks = data / "work" / "local-coder"
    tasks.mkdir(parents=True)
    result, recorded = _preflight(
        monkeypatch, tmp_path, tasks, ["pydoclint src/wrong.py"], "feature", ["src/wrong.py"]
    )
    assert result == (False, "check fails before any change: pydoclint src/wrong.py (exit 1)")
    assert recorded == ["pydoclint src/wrong.py"]


def test_fix_pydoclint_other_returns_false(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """kind fix with pydoclint src/other.py must still record the call and return False."""
    data = tmp_path / "data"
    tasks = data / "work" / "local-coder"
    tasks.mkdir(parents=True)
    result, recorded = _preflight(
        monkeypatch, tmp_path, tasks, ["pydoclint src/other.py"], "fix", ["src/other.py"]
    )
    assert result == (False, "check fails before any change: pydoclint src/other.py (exit 1)")
    assert recorded == ["pydoclint src/other.py"]


def test_fix_pydoclint_wrong_other_returns_false(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """kind fix with pydoclint src/wrong.py src/other.py must still record the call and return False."""
    data = tmp_path / "data"
    tasks = data / "work" / "local-coder"
    tasks.mkdir(parents=True)
    result, recorded = _preflight(
        monkeypatch,
        tmp_path,
        tasks,
        ["pydoclint src/wrong.py src/other.py"],
        "fix",
        ["src/wrong.py", "src/other.py"],
    )
    assert result == (
        False,
        "check fails before any change: pydoclint src/wrong.py src/other.py (exit 1)",
    )
    assert recorded == ["pydoclint src/wrong.py src/other.py"]
