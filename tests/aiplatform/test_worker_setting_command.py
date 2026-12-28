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


# -- shared autouse fixture ------------------------------------------------


@pytest.fixture(autouse=True)
def _isolate_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate every test with tmp_path-backed globals and safe fakes.

    Replaces tq.ROOT, EXPORT_DIR, OUTBOX_DIR under *tmp_path* and patches
    supervise, take_lock, run_export.prune, Window and restart_requested.
    The default fake *supervise* raises immediately so that any test which
    forgets its own patch does not start a real supervisor.
    """
    exported_dir = tmp_path / "exported"
    outbox_dir = tmp_path / "outbox"
    monkeypatch.setattr(tq, "ROOT", tmp_path)
    monkeypatch.setattr(tq, "EXPORT_DIR", exported_dir)
    monkeypatch.setattr(tq, "OUTBOX_DIR", outbox_dir)

    def _fail_supervise(*args, **kwargs):
        """Fail immediately on unexpected startup."""
        raise RuntimeError("supervise was called without a proper test patch")

    monkeypatch.setattr(tq, "supervise", _fail_supervise)
    monkeypatch.setattr(tq, "take_lock", _inert_lock)
    monkeypatch.setattr(tq.run_export, "prune", lambda *a, **kw: None)
    monkeypatch.setattr(tq, "Window", lambda *a, **kw: None)
    monkeypatch.setattr(tq, "restart_requested", lambda *a, **kw: False)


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


# -- main exercise: parametrize n=1 and n=8 for override workers -----------


@pytest.mark.parametrize("n", [1, 8])
def test_run_with_override_workers(tmp_path: Path, n: int) -> None:
    """Parametrized test: CLI --workers n overrides opposite disk value with 'override'."""
    _reset_fake_supervise()
    workers_file = tmp_path / "workers"
    # Write the opposite count
    opposite = 9 - n  # 9-1=8, 9-8=1
    workers_file.write_text(f"{opposite}\n")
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
            sys, "argv", ["task_queue.py", "run", "--root", str(tmp_path), "--workers", str(n)]
        ),
    ):
        tq.main()

    assert _fake_supervise.initial_workers == n
    assert _fake_supervise.initial_observation is not None
    assert _fake_supervise.initial_observation[0:2] == (n, "override")
    # count callback should be None because --workers was specified
    assert _fake_supervise.initial_count is None


# -- argparse rejects 0 and 9 without starting anything -------------------


def test_argparse_rejects_zero_workers(capsys: pytest.CaptureFixture, tmp_path: Path) -> None:
    """Argparse rejects --workers 0 without starting anything."""
    _reset_fake_supervise()
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir(exist_ok=True)
    with (
        patch.object(
            sys, "argv", ["task_queue.py", "run", "--root", str(empty_dir), "--workers", "0"]
        ),
        pytest.raises(SystemExit) as exc,
    ):
        tq.main()

    assert exc.value.code == 2

    # supervise should not have been called at all
    assert _fake_supervise.initial_workers is None


def test_argparse_rejects_nine_workers(capsys: pytest.CaptureFixture, tmp_path: Path) -> None:
    """Argparse rejects --workers 9 (over MAX) without starting anything."""
    _reset_fake_supervise()
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir(exist_ok=True)
    with (
        patch.object(
            sys, "argv", ["task_queue.py", "run", "--root", str(empty_dir), "--workers", "9"]
        ),
        pytest.raises(SystemExit) as exc,
    ):
        tq.main()

    assert exc.value.code == 2

    # supervise should not have been called at all
    assert _fake_supervise.initial_workers is None


# -- worker_setting with override guards file read -------------------------


def test_worker_setting_override_no_file_access(tmp_path: Path) -> None:
    """worker_setting with override does not access the workers file."""
    workers_file = tmp_path / "workers"
    workers_file.write_text("99")

    sentinel = tmp_path / "sentinel"
    assert not sentinel.exists()

    # Real no-read proof: patch the file read with a raising spy only
    # during the override call, then assert the spy was never called.
    call_count = [0]

    def _raising_read_text(*args, **kwargs):
        call_count[0] += 1
        raise OSError("file read must not happen")

    with patch.object(Path, "read_text", side_effect=_raising_read_text):
        count, origin = tq.worker_setting(tmp_path, override=5)
        assert count == 5
        assert origin == "override"
        assert call_count[0] == 0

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
