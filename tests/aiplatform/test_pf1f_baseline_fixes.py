"""Tests for pf1f baseline fixes: run_contained arg fix and _preflight_or_fail helper."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"


@pytest.fixture(autouse=True)
def _setup_task_queue(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    # Insert a fake run module so run_contained can be called without docker
    _fake_run = type(
        "run",
        (),
        {
            "IMAGE": "fake-image",
            "TASKS": tmp_path / "work",
            "run_args": lambda *a: [],
            "proxy_problems": lambda *a: [],
        },
    )
    monkeypatch.setitem(sys.modules, "run", _fake_run)

    _SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
    assert _SPEC is not None and _SPEC.loader is not None
    tq = importlib.util.module_from_spec(_SPEC)
    _SPEC.loader.exec_module(tq)

    monkeypatch.setattr(tq, "_base_sha", lambda base: "a" * 40)
    return tq


# ---------------------------------------------------------------------------
# preflight calls run_contained with clone_dir (not clone)
# ---------------------------------------------------------------------------


class TestPreflightRunContainedArg:
    """Verify preflight passes clone_dir to run_contained, not clone."""

    def test_run_contained_receives_clone_dir(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, _setup_task_queue: Any
    ) -> None:
        """run_contained is called with d such that d / 'repo' is the clone folder."""
        tq = _setup_task_queue

        # Create the fake spec file
        _root = tmp_path / "fake_queue_root"
        _root.mkdir(parents=True, exist_ok=True)
        (_root / "tasks").mkdir(exist_ok=True)
        (_root / "tasks" / "test-task.md").write_text("---\nchecks:\n  - ruff check a/x.py\n---\n")

        captured_dirs: list[Path] = []

        def fake_run_contained(
            run: Any, check_dir: Path, *args: Any, **kwargs: Any
        ) -> tuple[bool, str]:
            captured_dirs.append(check_dir)
            return True, "ok"

        monkeypatch.setattr(tq, "run_contained", fake_run_contained)

        # Mock baseline_checks in preflight's globals so run_contained gets called
        def fake_baseline_checks(checks: list[str], exists: Any) -> list[str]:
            return ["ruff check a/x.py"]

        monkeypatch.setitem(tq.preflight.__globals__, "baseline_checks", fake_baseline_checks)

        # Monkeypatch sh to do nothing (simulate successful clone)
        monkeypatch.setattr(tq, "sh", lambda *a, **kw: 0)

        # Create a minimal task
        task: dict[str, Any] = {"id": "test-task", "class": "TestClass"}

        # Create a fake queue with a root
        class FakeQueue:
            pass

        q = FakeQueue()
        q.root = _root
        log = tmp_path / "fake_log"

        tq.preflight(task, "main", q, log)

        # Verify run_contained was called with clone_dir (not clone)
        assert len(captured_dirs) == 1
        d = captured_dirs[0]
        # The key check: d should be clone_dir, so d / "repo" is the clone folder
        expected_clone_dir = tmp_path / "work" / "preflight-test-task"
        assert d == expected_clone_dir


# ---------------------------------------------------------------------------
# _preflight_or_fail
# ---------------------------------------------------------------------------


class TestPreflightOrFail:
    """Tests for the _preflight_or_fail helper."""

    def test_raises_attempt_failed_on_preflight_failure(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, _setup_task_queue: Any
    ) -> None:
        """_preflight_or_fail raises AttemptFailed with final=True when preflight fails."""
        tq = _setup_task_queue

        task: dict[str, Any] = {"id": "test-task", "class": "TestClass", "attempts": 1}
        task["baseline_ok"] = False

        class FakeQueue:
            pass

        q = FakeQueue()
        q.root = tmp_path / "fake_queue_root"
        log = tmp_path / "fake_log"

        # Monkeypatch preflight to return failure
        def fake_preflight(task: Any, base: str, q: Any, log: Any) -> tuple[bool, str]:
            return (False, "x")

        monkeypatch.setattr(tq, "preflight", fake_preflight)

        try:
            try:
                tq._preflight_or_fail(task, "main", q, log)
                raise AssertionError("Should have raised AttemptFailed")
            except tq.AttemptFailed as e:
                assert e.final is True
                assert e.feedback == ""
        finally:
            pass

    def test_sets_baseline_ok_on_success(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, _setup_task_queue: Any
    ) -> None:
        """_preflight_or_fail sets baseline_ok=True when preflight succeeds."""
        tq = _setup_task_queue

        task: dict[str, Any] = {"id": "test-task", "class": "TestClass", "attempts": 1}
        task["baseline_ok"] = False

        class FakeQueue:
            pass

        q = FakeQueue()
        q.root = tmp_path / "fake_queue_root"
        log = tmp_path / "fake_log"

        # Monkeypatch preflight to return success
        def fake_preflight(task: Any, base: str, q: Any, log: Any) -> tuple[bool, str]:
            return (True, "ok")

        monkeypatch.setattr(tq, "preflight", fake_preflight)

        tq._preflight_or_fail(task, "main", q, log)
        assert task["baseline_ok"] is True

    def test_does_not_call_preflight_when_attempts_is_2(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, _setup_task_queue: Any
    ) -> None:
        """_preflight_or_fail doesn't call preflight on a task with attempts 2."""
        tq = _setup_task_queue

        task: dict[str, Any] = {"id": "test-task", "class": "TestClass", "attempts": 2}
        task["baseline_ok"] = False

        class FakeQueue:
            pass

        q = FakeQueue()
        q.root = tmp_path / "fake_queue_root"
        log = tmp_path / "fake_log"

        # Monkeypatch preflight to track calls
        call_count = 0

        def fake_preflight(task: Any, base: str, q: Any, log: Any) -> tuple[bool, str]:
            nonlocal call_count
            call_count += 1
            return (True, "ok")

        monkeypatch.setattr(tq, "preflight", fake_preflight)

        tq._preflight_or_fail(task, "main", q, log)
        assert call_count == 0, f"preflight was called {call_count} times"
        assert task["baseline_ok"] is False
