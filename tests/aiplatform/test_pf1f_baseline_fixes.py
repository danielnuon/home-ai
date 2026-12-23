"""Tests for pf1f baseline fixes: run_contained arg fix and _preflight_or_fail helper."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)

# Insert a fake run module so run_contained can be called without docker
_fake_run = type(
    "run",
    (),
    {
        "IMAGE": "fake-image",
        "run_args": lambda *a: [],
        "proxy_problems": lambda *a: [],
    },
)
sys.modules["run"] = _fake_run

_SPEC.loader.exec_module(tq)


# ---------------------------------------------------------------------------
# preflight calls run_contained with clone_dir (not clone)
# ---------------------------------------------------------------------------


class TestPreflightRunContainedArg:
    """Verify preflight passes clone_dir to run_contained, not clone."""

    def test_run_contained_receives_clone_dir(self) -> None:
        """run_contained is called with d such that d / 'repo' is the clone folder."""
        # Create the fake spec file
        _root = Path("/tmp/fake_queue_root")
        _root.mkdir(parents=True, exist_ok=True)
        (_root / "tasks").mkdir(exist_ok=True)
        (_root / "tasks" / "test-task.md").write_text("---\nchecks:\n  - ruff check a/x.py\n---\n")

        captured_dirs: list[Path] = []

        original_run_contained = tq.run_contained

        def fake_run_contained(
            run: Any, check_dir: Path, *args: Any, **kwargs: Any
        ) -> tuple[bool, str]:
            captured_dirs.append(check_dir)
            return True, "ok"

        tq.run_contained = fake_run_contained

        # Mock baseline_checks in preflight's globals so run_contained gets called
        original_baseline_checks = tq.preflight.__globals__["baseline_checks"]

        def fake_baseline_checks(checks: list[str], exists: Any) -> list[str]:
            return ["ruff check a/x.py"]

        tq.preflight.__globals__["baseline_checks"] = fake_baseline_checks

        try:
            # Create a minimal task
            task: dict[str, Any] = {"id": "test-task", "class": "TestClass"}

            # Create a fake queue with a root
            class FakeQueue:
                pass

            q = FakeQueue()
            q.root = _root
            log = Path("/tmp/fake_log")

            # Monkeypatch sh to do nothing (simulate successful clone)
            original_sh = tq.sh
            tq.sh = lambda *a, **kw: 0

            try:
                tq.preflight(task, "main", q, log)
            finally:
                tq.sh = original_sh

            # Verify run_contained was called with clone_dir (not clone)
            assert len(captured_dirs) == 1
            d = captured_dirs[0]
            # The key check: d should be clone_dir, so d / "repo" is the clone folder
            expected_clone_dir = _root / "preflight" / task["id"]
            assert d == expected_clone_dir
        finally:
            tq.run_contained = original_run_contained
            tq.preflight.__globals__["baseline_checks"] = original_baseline_checks


# ---------------------------------------------------------------------------
# _preflight_or_fail
# ---------------------------------------------------------------------------


class TestPreflightOrFail:
    """Tests for the _preflight_or_fail helper."""

    def test_raises_attempt_failed_on_preflight_failure(self) -> None:
        """_preflight_or_fail raises AttemptFailed with final=True when preflight fails."""
        task: dict[str, Any] = {"id": "test-task", "class": "TestClass", "attempts": 1}
        task["baseline_ok"] = False

        class FakeQueue:
            pass

        q = FakeQueue()
        q.root = Path("/tmp/fake_queue_root")
        log = Path("/tmp/fake_log")

        # Monkeypatch preflight to return failure
        original_preflight = tq.preflight

        def fake_preflight(task: Any, base: str, q: Any, log: Any) -> tuple[bool, str]:
            return (False, "x")

        tq.preflight = fake_preflight

        try:
            try:
                tq._preflight_or_fail(task, "main", q, log)
                raise AssertionError("Should have raised AttemptFailed")
            except tq.AttemptFailed as e:
                assert e.final is True
                assert e.feedback == ""
        finally:
            tq.preflight = original_preflight

    def test_sets_baseline_ok_on_success(self) -> None:
        """_preflight_or_fail sets baseline_ok=True when preflight succeeds."""
        task: dict[str, Any] = {"id": "test-task", "class": "TestClass", "attempts": 1}
        task["baseline_ok"] = False

        class FakeQueue:
            pass

        q = FakeQueue()
        q.root = Path("/tmp/fake_queue_root")
        log = Path("/tmp/fake_log")

        # Monkeypatch preflight to return success
        original_preflight = tq.preflight

        def fake_preflight(task: Any, base: str, q: Any, log: Any) -> tuple[bool, str]:
            return (True, "ok")

        tq.preflight = fake_preflight

        try:
            tq._preflight_or_fail(task, "main", q, log)
            assert task["baseline_ok"] is True
        finally:
            tq.preflight = original_preflight

    def test_does_not_call_preflight_when_attempts_is_2(self) -> None:
        """_preflight_or_fail doesn't call preflight on a task with attempts 2."""
        task: dict[str, Any] = {"id": "test-task", "class": "TestClass", "attempts": 2}
        task["baseline_ok"] = False

        class FakeQueue:
            pass

        q = FakeQueue()
        q.root = Path("/tmp/fake_queue_root")
        log = Path("/tmp/fake_log")

        # Monkeypatch preflight to track calls
        original_preflight = tq.preflight
        call_count = 0

        def fake_preflight(task: Any, base: str, q: Any, log: Any) -> tuple[bool, str]:
            nonlocal call_count
            call_count += 1
            return (True, "ok")

        tq.preflight = fake_preflight

        try:
            tq._preflight_or_fail(task, "main", q, log)
            assert call_count == 0, f"preflight was called {call_count} times"
            assert task["baseline_ok"] is False
        finally:
            tq.preflight = original_preflight
