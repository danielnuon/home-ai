"""Tests for observe_workers and the worker_observation attribute."""

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq


def test_default_observation(tmp_path: Path) -> None:
    """A queue with no workers file gets the default observation."""
    q = tq.Queue(tmp_path)
    assert q.worker_observation is None
    with patch("task_queue.now", return_value="2025-01-01T00:00:00+00:00"):
        count = tq.observe_workers(q)
    assert count == tq.WORKERS_DEFAULT
    assert q.worker_observation is not None
    assert q.worker_observation[0] == tq.WORKERS_DEFAULT
    assert q.worker_observation[1] == "default"
    assert q.worker_observation[2] == "2025-01-01T00:00:00+00:00"


def test_explicit_default_same_number_new_cause(tmp_path: Path) -> None:
    """When count is same but reason changed, observation is updated."""
    with patch("task_queue.now", return_value="2025-01-01T00:00:00+00:00"):
        # First call: default
        q = tq.Queue(tmp_path)
        count1 = tq.observe_workers(q)
    assert count1 == tq.WORKERS_DEFAULT
    ts1 = q.worker_observation[2]

    # Create a workers file with the default value — reason changes to 'pinned'
    (tmp_path / "workers").write_text("2\n")
    with patch("task_queue.now", return_value="2025-06-15T12:00:00+00:00"):
        count2 = tq.observe_workers(q)
    assert count2 == tq.WORKERS_DEFAULT
    assert q.worker_observation[1] == "pinned"
    ts2 = q.worker_observation[2]
    assert ts2 != ts1


def test_unchanged_observation_keeps_timestamp(tmp_path: Path) -> None:
    """Calling observe_workers again without changes never calls now again."""
    (tmp_path / "workers").write_text("3\n")

    with patch("task_queue.now", return_value="2025-06-15T12:00:00+00:00"):
        q = tq.Queue(tmp_path)
        count = tq.observe_workers(q)
    assert count == 3
    assert q.worker_observation[1] == "pinned"
    ts1 = q.worker_observation[2]

    # Second call — same count and reason, timestamp should NOT change
    with patch("task_queue.now", return_value="2099-01-01T00:00:00+00:00") as mock_now:
        count2 = tq.observe_workers(q)
        assert count2 == 3
        assert q.worker_observation[2] == ts1
        mock_now.assert_not_called()


def test_count_change(tmp_path: Path) -> None:
    """When the count changes, observation is updated with a new timestamp."""
    (tmp_path / "workers").write_text("2\n")

    with patch("task_queue.now", return_value="2025-01-01T00:00:00+00:00"):
        q = tq.Queue(tmp_path)
        count1 = tq.observe_workers(q)
    assert count1 == 2
    ts1 = q.worker_observation[2]

    # Change the workers file
    (tmp_path / "workers").write_text("4\n")
    with patch("task_queue.now", return_value="2025-06-15T12:00:00+00:00"):
        count2 = tq.observe_workers(q)
    assert count2 == 4
    assert q.worker_observation[2] != ts1


def test_override(tmp_path: Path) -> None:
    """An override value is used and reason is 'override'."""
    with patch("task_queue.now", return_value="2025-01-01T00:00:00+00:00"):
        q = tq.Queue(tmp_path)
        count = tq.observe_workers(q, override=5)
    assert count == 5
    assert q.worker_observation[1] == "override"


def test_fallback_after_removal(tmp_path: Path) -> None:
    """Removing the workers file falls back to default."""
    (tmp_path / "workers").write_text("3\n")

    with patch("task_queue.now", return_value="2025-01-01T00:00:00+00:00"):
        q = tq.Queue(tmp_path)
        count1 = tq.observe_workers(q)
    assert count1 == 3
    assert q.worker_observation[1] == "pinned"

    # Remove the workers file
    (tmp_path / "workers").unlink()
    with patch("task_queue.now", return_value="2025-06-15T12:00:00+00:00"):
        count2 = tq.observe_workers(q)
    assert count2 == tq.WORKERS_DEFAULT
    assert q.worker_observation[1] == "default"


def test_no_worker_count_changed_by_observer(tmp_path: Path) -> None:
    """The observer never sets q.workers."""
    q = tq.Queue(tmp_path)
    assert q.workers is None
    tq.observe_workers(q)
    assert q.workers is None


def test_no_file_changed_by_observer(tmp_path: Path) -> None:
    """The observer never writes to the filesystem."""
    # Record only the "workers" file since Queue.__init__ creates subdirs
    (tmp_path / "workers").write_text("2\n")
    # Queue.__init__ creates subdirs; observer must not create new files

    q = tq.Queue(tmp_path)
    tq.observe_workers(q)

    assert (tmp_path / "workers").exists()
    assert (tmp_path / "workers").read_text().strip() == "2"
