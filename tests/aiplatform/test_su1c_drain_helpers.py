"""Tests for _poll_update and _finish helpers (decision su1c)."""

import importlib.util
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def make_queue(tmp_path: Path) -> Any:
    """Create a minimal Queue under tmp_path."""
    q = tq.Queue(tmp_path / "q")
    # Ensure required directories exist
    (q.root / "inbox").mkdir(parents=True, exist_ok=True)
    (q.root / "tasks").mkdir(parents=True, exist_ok=True)
    (q.root / "logs").mkdir(parents=True, exist_ok=True)
    # Create an empty log file so we can read it later
    (q.root / "logs" / "supervisor.log").touch()
    return q


def test_poll_update_cooldown_skips_call(tmp_path: Path) -> None:
    """Before UPDATE_CHECK_S has passed, update_check is skipped and inputs are returned."""
    q = make_queue(tmp_path)
    called = False

    def update_check() -> str | None:
        nonlocal called
        called = True
        return None

    # Patch time.monotonic on the task_queue module
    original_monotonic = tq.time.monotonic
    try:
        tq.time.monotonic = lambda: 100.0
        last_check = 99.0
        result_time, result_draining = tq._poll_update(q, update_check, last_check, None)
        assert not called, "update_check should not be called within cooldown"
        assert result_time == last_check
        assert result_draining is None
    finally:
        tq.time.monotonic = original_monotonic


def test_poll_update_after_cooldown_calls_check(tmp_path: Path) -> None:
    """After UPDATE_CHECK_S has passed, update_check is called once and the new time comes back."""
    q = make_queue(tmp_path)
    call_count = 0

    def update_check() -> str | None:
        nonlocal call_count
        call_count += 1
        return None

    original_monotonic = tq.time.monotonic
    try:
        # Make the difference exceed UPDATE_CHECK_S (600s)
        tq.time.monotonic = lambda: 700.0
        last_check = 0.0
        result_time, result_draining = tq._poll_update(q, update_check, last_check, None)
        assert call_count == 1, "update_check should be called once"
        assert result_time == 700.0
        assert result_draining is None
    finally:
        tq.time.monotonic = original_monotonic


def test_poll_update_draining_skips_call(tmp_path: Path) -> None:
    """When draining is set, update_check is never called."""
    q = make_queue(tmp_path)
    called = False

    def update_check() -> str | None:
        nonlocal called
        called = True
        return None

    original_monotonic = tq.time.monotonic
    try:
        tq.time.monotonic = lambda: 700.0
        last_check = 0.0
        result_time, result_draining = tq._poll_update(q, update_check, last_check, "reason")
        assert not called, "update_check should not be called when draining"
        assert result_time == last_check
        assert result_draining == "reason"
    finally:
        tq.time.monotonic = original_monotonic


def test_poll_update_sha_logs_message(tmp_path: Path) -> None:
    """A sha return logs the message with its first 12 characters."""
    q = make_queue(tmp_path)
    sha = "a" * 40

    def update_check() -> str | None:
        return sha

    original_monotonic = tq.time.monotonic
    try:
        tq.time.monotonic = lambda: 700.0
        last_check = 0.0
        tq._poll_update(q, update_check, last_check, None)

        log_text = (q.root / "logs" / "supervisor.log").read_text()
        expected = (
            f"queue code changed on main ({sha[:12]}); finishing running tasks, then restarting"
        )
        assert expected in log_text
    finally:
        tq.time.monotonic = original_monotonic


def test_finish_without_draining(tmp_path: Path) -> None:
    """_finish without draining writes status and no supervisor.restart."""
    q = make_queue(tmp_path)
    tq._finish(q, None)

    # status.json should exist
    assert (q.root / "status.json").exists()
    # supervisor.restart should NOT exist
    assert not (q.root / "control" / "supervisor.restart").exists()
    # log should not contain the exit message
    log_text = (q.root / "logs" / "supervisor.log").read_text()
    assert "exiting to pick up new queue code" not in log_text


def test_finish_with_draining(tmp_path: Path) -> None:
    """With draining it writes both and logs the exit message."""
    q = make_queue(tmp_path)
    tq._finish(q, "reason")

    # status.json should exist
    assert (q.root / "status.json").exists()
    # supervisor.restart should exist
    assert (q.root / "control" / "supervisor.restart").exists()
    # log should contain the exit message
    log_text = (q.root / "logs" / "supervisor.log").read_text()
    assert "exiting to pick up new queue code" in log_text
