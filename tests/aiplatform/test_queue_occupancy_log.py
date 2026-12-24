"""Tests for the queue's pre-dispatch occupancy snapshot (decision oc4t)."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def fake_runner(fail: set[str], calls: list[tuple[str, str, int]]) -> Any:
    """A runner that records (id, base, attempt) and fails the ids in ``fail``."""

    def run(task: dict[str, Any], base: str, q: Any) -> dict[str, Any]:
        calls.append((task["id"], base, task["attempts"]))
        if task["id"] in fail:
            return {"ok": False, "note": "agent ended LimitsExceeded"}
        return {"ok": True, "branch": f"local/{task['id']}", "note": "checks passed"}

    return run


def make(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with one task per keyword (id -> extra front matter lines)."""
    q = tq.Queue(tmp_path / "q")
    for task_id, extra in specs.items():
        text = f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# Task {task_id}\n"
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def test_pre_dispatch_occupancy_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Supervise writes one occupancy.jsonl line capturing the pre-dispatch snapshot."""
    memory = {"pressure_level": 2, "swap_used_mb": 10.5}
    monkeypatch.setattr(tq.host_stats, "read_host", lambda: memory)

    q = make(tmp_path, a="", b="", c="gates: [missing_gate]\n")
    calls: list[tuple[str, str, int]] = []
    tq.supervise(q, 1, fake_runner(set(), calls), idle_poll_s=0.01)

    occupancy_path = q.root / "occupancy.jsonl"
    assert occupancy_path.exists(), "occupancy.jsonl must exist after supervise"

    lines = occupancy_path.read_text().strip().splitlines()
    assert len(lines) == 1, f"Expected exactly one occupancy record, got {len(lines)}"

    record = json.loads(lines[0])

    assert set(record.keys()) == {"time", "running", "ready", "eligible", *memory}
    assert record["pressure_level"] == 2
    assert record["swap_used_mb"] == 10.5

    assert record["running"] == 0
    assert record["ready"] == 2
    assert record["eligible"] == 0

    time_str = record["time"]
    assert "T" in time_str
    assert "+" in time_str or time_str.endswith("Z")

    assert len(calls) == 2, "Both runnable jobs should have been dispatched"


def test_occupancy_jsonl_is_directory(tmp_path: Path) -> None:
    """When occupancy.jsonl is a directory, logging fails silently and both jobs still run."""
    q = make(tmp_path, a="", b="", c="gates: [missing_gate]\n")
    occupancy_path = q.root / "occupancy.jsonl"
    occupancy_path.mkdir()

    calls: list[tuple[str, str, int]] = []
    tq.supervise(q, 1, fake_runner(set(), calls), idle_poll_s=0.01)

    assert len(calls) == 2, "Both runnable jobs should have been dispatched despite directory"
