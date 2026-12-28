"""Tests that export_view reports the source of a live worker setting."""

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq


def test_pinned_worker_metadata(tmp_path: Path) -> None:
    """A pinned workers file produces pinned metadata in the export."""
    (tmp_path / "workers").write_text("4\n")
    q = tq.Queue(tmp_path)
    with patch("task_queue.now", return_value="2025-01-01T00:00:00+00:00"):
        count = tq.observe_workers(q)
    q.workers = count
    view = tq.export_view(q, [], {}, {})
    assert view["workers"] == 4
    assert view["workers_pinned"] is True
    assert view["workers_reason"] == "pinned"
    assert view["workers_since"] == "2025-01-01T00:00:00+00:00"


def test_default_worker_metadata(tmp_path: Path) -> None:
    """A missing workers file produces default metadata in the export."""
    q = tq.Queue(tmp_path)
    with patch("task_queue.now", return_value="2025-06-15T12:00:00+00:00"):
        count = tq.observe_workers(q)
    q.workers = count
    view = tq.export_view(q, [], {}, {})
    assert view["workers"] == tq.WORKERS_DEFAULT
    assert view["workers_pinned"] is False
    assert view["workers_reason"] == "default"
    assert view["workers_since"] == "2025-06-15T12:00:00+00:00"


def test_override_worker_metadata(tmp_path: Path) -> None:
    """An override value produces override metadata in the export."""
    q = tq.Queue(tmp_path)
    with patch("task_queue.now", return_value="2025-03-01T10:00:00+00:00"):
        count = tq.observe_workers(q, override=6)
    q.workers = count
    view = tq.export_view(q, [], {}, {})
    assert view["workers"] == 6
    assert view["workers_pinned"] is True
    assert view["workers_reason"] == "override"
    assert view["workers_since"] == "2025-03-01T10:00:00+00:00"


def test_missing_observation_exposes_no_new_fields(tmp_path: Path) -> None:
    """Without an observation, no metadata fields appear."""
    q = tq.Queue(tmp_path)
    q.workers = 3
    view = tq.export_view(q, [], {}, {})
    assert view["workers"] == 3
    assert "workers_pinned" not in view
    assert "workers_reason" not in view
    assert "workers_since" not in view


def test_mismatched_count_exposes_no_new_fields(tmp_path: Path) -> None:
    """When observation count differs from q.workers, no metadata fields appear."""
    (tmp_path / "workers").write_text("5\n")
    q = tq.Queue(tmp_path)
    with patch("task_queue.now", return_value="2025-01-01T00:00:00+00:00"):
        tq.observe_workers(q)
    q.workers = 3
    view = tq.export_view(q, [], {}, {})
    assert view["workers"] == 3
    assert "workers_pinned" not in view
    assert "workers_reason" not in view
    assert "workers_since" not in view


def test_unknown_reason_exposes_no_new_fields(tmp_path: Path) -> None:
    """When observation reason is unknown, no metadata fields appear."""
    q = tq.Queue(tmp_path)
    q.worker_observation = (2, "unknown", "2025-01-01T00:00:00+00:00")
    q.workers = 2
    view = tq.export_view(q, [], {}, {})
    assert view["workers"] == 2
    assert "workers_pinned" not in view
    assert "workers_reason" not in view
    assert "workers_since" not in view
