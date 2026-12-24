"""Tests for host_stats integration in _log_occupancy (decision ms4)."""

import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None

tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def test_log_occupancy_includes_host_stats(tmp_path: Path) -> None:
    """_log_occupancy merges host_stats.read_host() into the occupancy line."""
    q = tq.Queue(tmp_path / "q")
    with patch.object(
        tq.host_stats, "read_host", return_value={"pressure_level": 2, "swap_used_mb": 10.5}
    ):
        tq._log_occupancy(q, running=3, ready=[])
    lines = (q.root / "occupancy.jsonl").read_text().strip().split("\n")
    last = json.loads(lines[-1])
    assert last["running"] == 3
    assert last["ready"] == 0
    assert last["pressure_level"] == 2
    assert last["swap_used_mb"] == 10.5


def test_log_occupancy_with_none_host_stats(tmp_path: Path) -> None:
    """When read_host returns both None, the keys are present with null."""
    q = tq.Queue(tmp_path / "q")
    with patch.object(
        tq.host_stats, "read_host", return_value={"pressure_level": None, "swap_used_mb": None}
    ):
        tq._log_occupancy(q, running=3, ready=[])
    lines = (q.root / "occupancy.jsonl").read_text().strip().split("\n")
    last = json.loads(lines[-1])
    assert last["running"] == 3
    assert last["ready"] == 0
    assert last["pressure_level"] is None
    assert last["swap_used_mb"] is None
