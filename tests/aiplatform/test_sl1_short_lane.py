"""Tests for the short-lane scheduling decision (choose)."""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def test_two_long_one_short_ready_no_running_free_2() -> None:
    """Two long and one short ready, nothing running, free 2."""
    ready = [
        {"id": "a", "minutes": 60},
        {"id": "b", "minutes": 70},
        {"id": "c", "minutes": 10},
    ]
    running: list[dict] = []
    result = tq.choose(ready, running, 2)
    assert [t["id"] for t in result] == ["a", "c"]


def test_long_running_ready_long_then_short_free_1() -> None:
    """One long running, ready long then short, free 1: returns the short."""
    ready = [
        {"id": "a", "minutes": 60},
        {"id": "b", "minutes": 10},
    ]
    running = [{"id": "x", "minutes": 50}]
    result = tq.choose(ready, running, 1)
    assert [t["id"] for t in result] == ["b"]


def test_long_running_only_long_ready_free_1() -> None:
    """One long running, only long ready, free 1: returns that long."""
    ready = [
        {"id": "a", "minutes": 60},
    ]
    running = [{"id": "x", "minutes": 50}]
    result = tq.choose(ready, running, 1)
    assert [t["id"] for t in result] == ["a"]


def test_two_short_ready_free_2() -> None:
    """Two short ready, free 2: both, in order."""
    ready = [
        {"id": "a", "minutes": 10},
        {"id": "b", "minutes": 20},
    ]
    running: list[dict] = []
    result = tq.choose(ready, running, 2)
    assert [t["id"] for t in result] == ["a", "b"]


def test_free_0_returns_empty() -> None:
    """Free 0: []; the input lists are unchanged afterwards."""
    ready = [
        {"id": "a", "minutes": 10},
        {"id": "b", "minutes": 60},
    ]
    running: list[dict] = []
    ready_copy = [dict(t) for t in ready]
    result = tq.choose(ready, running, 0)
    assert result == []
    assert ready == ready_copy


def test_no_minutes_key_counts_as_short() -> None:
    """A task with no minutes key counts as short."""
    ready = [
        {"id": "a", "minutes": 60},
        {"id": "b"},
    ]
    running: list[dict] = []
    result = tq.choose(ready, running, 2)
    assert [t["id"] for t in result] == ["a", "b"]
