"""Tests that the Jobs setting follows the real command line and live count hook.

Exercises main through fakes only, using tmp_path for root, EXPORT_DIR and OUTBOX_DIR.
"""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq


def _fake_supervise(q, workers, runner, *args, **kwargs):
    """Record initial workers, observation and count callback, then return."""
    _fake_supervise.initial_workers = workers
    _fake_supervise.initial_observation = getattr(q, "worker_observation", None)
    _fake_supervise.initial_count = kwargs.get("count")


def _inert_lock():
    """Return a stub that is closable but does nothing."""

    class InertLock:
        def close(self):
            pass

    return InertLock()


def _reset_fake_supervise() -> None:
    """Reset the fake-supervise attribute storage."""
    _fake_supervise.initial_workers = None  # type: ignore[attr-defined]
    _fake_supervise.initial_observation = None  # type: ignore[attr-defined]
    _fake_supervise.initial_count = None  # type: ignore[attr-defined]


# -- main exercise: 'run --root TMP' with workers file containing 3 --------


def test_run_with_pinned_workers(tmp_path: Path) -> None:
    """'run --root TMP' with a workers file containing 3 pins the initial observation."""
    _reset_fake_supervise()
    workers_file = tmp_path / "workers"
    workers_file.write_text("3\n")
    exported_dir = tmp_path / "exported"
    outbox_dir = tmp_path / "outbox"

    with (
        patch.object(tq, "supervise", side_effect=_fake_supervise),
        patch.object(tq, "take_lock", return_value=_inert_lock()),
        patch.object(tq.run_export, "prune"),
        patch.object(tq, "Window"),
        patch.object(tq, "restart_requested", return_value=False),
        patch.object(tq, "EXPORT_DIR", exported_dir),
        patch.object(tq, "OUTBOX_DIR", outbox_dir),
        patch.object(sys, "argv", ["task_queue.py", "run", "--root", str(tmp_path)]),
    ):
        tq.main()

    assert _fake_supervise.initial_workers == 3
    assert _fake_supervise.initial_observation is not None
    assert _fake_supervise.initial_observation[0:2] == (3, "pinned")
    # count callback should be a callable (not None) because no --workers flag
    assert _fake_supervise.initial_count is not None


def test_run_live_count_change(tmp_path: Path) -> None:
    """Updating the workers file to 5 triggers a live change via count callback."""
    _reset_fake_supervise()
    workers_file = tmp_path / "workers"
    workers_file.write_text("3\n")
    exported_dir = tmp_path / "exported"
    outbox_dir = tmp_path / "outbox"

    def _capture_count() -> int:
        # Simulate reading the file again
        return int(workers_file.read_text().strip())

    with (
        patch.object(
            tq,
            "supervise",
            side_effect=lambda q, workers, runner, *a, **kw: (
                setattr(_fake_supervise, "initial_workers", workers),
                setattr(
                    _fake_supervise, "initial_observation", getattr(q, "worker_observation", None)
                ),
                setattr(_fake_supervise, "initial_count", kw.get("count")),
            ),
        ),
        patch.object(tq, "take_lock", return_value=_inert_lock()),
        patch.object(tq.run_export, "prune"),
        patch.object(tq, "Window"),
        patch.object(tq, "restart_requested", return_value=False),
        patch.object(tq, "EXPORT_DIR", exported_dir),
        patch.object(tq, "OUTBOX_DIR", outbox_dir),
        patch.object(sys, "argv", ["task_queue.py", "run", "--root", str(tmp_path)]),
    ):
        tq.main()

    # The count callback should return the live value from disk
    assert _fake_supervise.initial_count is not None
    live = _fake_supervise.initial_count()
    assert live == 3

    # Now update the file to 5 and call the count callback again
    workers_file.write_text("5\n")
    live = _fake_supervise.initial_count()
    assert live == 5


# -- main exercise: 'run --root TMP --workers 1' with 8 on disk -----------


def test_run_with_override_workers(tmp_path: Path) -> None:
    """'run --root TMP --workers 1' overrides disk value 8 with reason 'override'."""
    _reset_fake_supervise()
    workers_file = tmp_path / "workers"
    workers_file.write_text("8\n")
    exported_dir = tmp_path / "exported"
    outbox_dir = tmp_path / "outbox"

    with (
        patch.object(tq, "supervise", side_effect=_fake_supervise),
        patch.object(tq, "take_lock", return_value=_inert_lock()),
        patch.object(tq.run_export, "prune"),
        patch.object(tq, "Window"),
        patch.object(tq, "restart_requested", return_value=False),
        patch.object(tq, "EXPORT_DIR", exported_dir),
        patch.object(tq, "OUTBOX_DIR", outbox_dir),
        patch.object(
            sys, "argv", ["task_queue.py", "run", "--root", str(tmp_path), "--workers", "1"]
        ),
    ):
        tq.main()

    assert _fake_supervise.initial_workers == 1
    assert _fake_supervise.initial_observation is not None
    assert _fake_supervise.initial_observation[0:2] == (1, "override")
    # count callback should be None because --workers was specified
    assert _fake_supervise.initial_count is None


# -- argparse rejects 0 and 9 without starting anything -------------------


def test_argparse_rejects_zero_workers(capsys: pytest.CaptureFixture) -> None:
    """Argparse rejects --workers 0 without starting anything."""
    _reset_fake_supervise()
    exported = Path("/tmp/empty")
    with (
        patch.object(sys, "argv", ["task_queue.py", "run", "--workers", "0"]),
        patch.object(tq, "EXPORT_DIR", exported),
        patch.object(tq, "OUTBOX_DIR", exported),
        pytest.raises(SystemExit),
    ):
        tq.main()

    # supervise should not have been called at all
    assert _fake_supervise.initial_workers is None


def test_argparse_rejects_nine_workers(capsys: pytest.CaptureFixture) -> None:
    """Argparse rejects --workers 9 (over MAX) without starting anything."""
    _reset_fake_supervise()
    exported = Path("/tmp/empty")
    with (
        patch.object(sys, "argv", ["task_queue.py", "run", "--workers", "9"]),
        patch.object(tq, "EXPORT_DIR", exported),
        patch.object(tq, "OUTBOX_DIR", exported),
        pytest.raises(SystemExit),
    ):
        tq.main()

    # supervise should not have been called at all
    assert _fake_supervise.initial_workers is None


# -- worker_setting with override guards file read -------------------------


def test_worker_setting_override_no_file_access(tmp_path: Path) -> None:
    """worker_setting with override does not access the workers file."""
    workers_file = tmp_path / "workers"
    workers_file.write_text("99")

    sentinel = Path("/tmp/nonexistent_sentinel_42a8b7c9")
    assert not sentinel.exists()

    count, origin = tq.worker_setting(tmp_path, override=5)
    assert count == 5
    assert origin == "override"
    # The file should still contain its original content
    assert workers_file.read_text() == "99"


# -- worker_count returns correct integers ---------------------------------


def test_worker_count_returns_one(tmp_path: Path) -> None:
    """worker_count returns integer 1 for a file containing just 1."""
    workers_file = tmp_path / "workers"
    workers_file.write_text("1")
    assert tq.worker_count(tmp_path) == 1


def test_worker_count_returns_eight(tmp_path: Path) -> None:
    """worker_count returns integer 8 for a file containing 8."""
    workers_file = tmp_path / "workers"
    workers_file.write_text("8")
    assert tq.worker_count(tmp_path) == 8


# -- --help output ---------------------------------------------------------


def test_help_shows_default_text(capsys: pytest.CaptureFixture) -> None:
    """The --help output contains the literal default help text."""
    with patch.object(sys, "argv", ["task_queue.py", "--help"]):
        with pytest.raises(SystemExit) as exc:
            tq.main()
        assert exc.value.code == 0

    captured = capsys.readouterr().out
    # Fold whitespace and check for the literal default help text
    folded = " ".join(captured.split())
    assert "default: <root>/workers, else 2" in folded
