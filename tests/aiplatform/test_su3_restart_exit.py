"""Tests for the restart-exit wiring (decision 230)."""

import importlib.util
import plistlib
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

_PLIST_PATH = (
    Path(__file__).resolve().parents[2]
    / "scripts"
    / "local-coder"
    / "com.aiplatform.local-queue.plist"
)


# --- restart_requested ---


def test_restart_requested_no_control_folder(tmp_path: Path) -> None:
    """False when there is no control folder."""
    assert tq.restart_requested(tmp_path) is False


def test_restart_requested_empty_control_folder(tmp_path: Path) -> None:
    """False when the control folder exists but is empty."""
    (tmp_path / "control").mkdir()
    assert tq.restart_requested(tmp_path) is False


def test_restart_requested_file_exists(tmp_path: Path) -> None:
    """True after touching control/supervisor.restart."""
    (tmp_path / "control").mkdir(parents=True, exist_ok=True)
    (tmp_path / "control" / "supervisor.restart").touch()
    assert tq.restart_requested(tmp_path) is True


# --- RESTART_EXIT ---


def test_restart_exit_value() -> None:
    """RESTART_EXIT is 75 and not 0."""
    assert tq.RESTART_EXIT == 75
    assert tq.RESTART_EXIT != 0


# --- plist checks ---


def test_plist_parses() -> None:
    """The plist parses with plistlib.load."""
    with open(_PLIST_PATH, "rb") as f:
        data = plistlib.load(f)
    assert isinstance(data, dict)


def test_plist_keepalive_successful_exit_false() -> None:
    """KeepAlive == {'SuccessfulExit': False}."""
    with open(_PLIST_PATH, "rb") as f:
        data = plistlib.load(f)
    assert data["KeepAlive"] == {"SuccessfulExit": False}


def test_plist_throttle_interval() -> None:
    """ThrottleInterval == 30."""
    with open(_PLIST_PATH, "rb") as f:
        data = plistlib.load(f)
    assert data["ThrottleInterval"] == 30


def test_plist_run_at_load() -> None:
    """RunAtLoad is still True."""
    with open(_PLIST_PATH, "rb") as f:
        data = plistlib.load(f)
    assert data["RunAtLoad"] is True


def test_plist_watch_paths() -> None:
    """The queue wakes for new tasks, control files and Brain's decisions."""
    with open(_PLIST_PATH, "rb") as f:
        data = plistlib.load(f)
    assert data["WatchPaths"] == [
        "OWNER_HOME/home-ai/queue/inbox",
        "OWNER_HOME/home-ai/queue/control",
        "/var/aiplatform/requests",
    ]


def test_plist_start_interval() -> None:
    """StartInterval is still 900."""
    with open(_PLIST_PATH, "rb") as f:
        data = plistlib.load(f)
    assert data["StartInterval"] == 900


# --- main exits with RESTART_EXIT ---


def test_main_exits_with_restart_exit(tmp_path: Path) -> None:
    """Main exits with RESTART_EXIT when the file exists."""

    class FakeLock:
        def close(self) -> None:
            pass

    class FakeQueue:
        def __init__(self, root: Path, export_dir: Any, outbox_dir: Any) -> None:
            self.root = root
            self._messages: list[str] = []

        def log(self, msg: str) -> None:
            self._messages.append(msg)

    def fake_supervise(*args: Any, **kwargs: Any) -> None:
        (tmp_path / "control").mkdir(parents=True, exist_ok=True)
        (tmp_path / "control" / "supervisor.restart").touch()

    with (
        patch.object(tq, "take_lock", return_value=FakeLock()),
        patch.object(tq, "supervise", fake_supervise),
        patch.object(tq, "run_export", prune=lambda f: None),
        patch.object(tq, "Queue", FakeQueue),
        patch.object(
            sys,
            "argv",
            ["task_queue.py", "run", "--root", str(tmp_path), "--workers", "1"],
        ),
    ):
        with pytest.raises(SystemExit) as exc_info:
            tq.main()
        assert exc_info.value.code == 75


def test_main_returns_normally_without_restart_file(tmp_path: Path) -> None:
    """Main returns normally when the file does not exist."""

    class FakeLock:
        def close(self) -> None:
            pass

    class FakeQueue:
        def __init__(self, root: Path, export_dir: Any, outbox_dir: Any) -> None:
            self.root = root
            self._messages: list[str] = []

        def log(self, msg: str) -> None:
            self._messages.append(msg)

    def fake_supervise(*args: Any, **kwargs: Any) -> None:
        pass

    with (
        patch.object(tq, "take_lock", return_value=FakeLock()),
        patch.object(tq, "supervise", fake_supervise),
        patch.object(tq, "run_export", prune=lambda f: None),
        patch.object(tq, "Queue", FakeQueue),
        patch.object(
            sys,
            "argv",
            ["task_queue.py", "run", "--root", str(tmp_path), "--workers", "1"],
        ),
    ):
        result = tq.main()
        assert result is None
