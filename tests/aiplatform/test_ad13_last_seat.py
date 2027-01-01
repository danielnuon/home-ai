"""Tests for the last-seat behaviour of directed.pick.

Verify that with one free worker and three running ordinary tasks,
pick chooses exactly one task, and that an atlas candidate is blocked
when another atlas task is already running.
"""

import sys
from pathlib import Path
from typing import Any

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import directed  # noqa: E402

choose = lambda ready, running, free: list(ready)[:free]  # noqa: E731


def task(id: str, **kw: Any) -> dict[str, Any]:
    """A task record with the given id and extra fields."""
    return {"id": id, **kw}


def test_one_ordinary_ready_when_alone() -> None:
    """One ordinary ready task is chosen when alone with free=1 and workers=4."""
    ready = [task("ordinary-1")]
    running = [
        task("running-1", state="running"),
        task("running-2", state="running"),
        task("running-3", state="running"),
    ]
    original_ready = list(ready)
    original_running = list(running)
    result = directed.pick(ready, running, free=1, workers=4, by_id={}, choose=choose)
    assert len(result) == 1
    assert result[0]["id"] == "ordinary-1"
    assert ready == original_ready
    assert running == original_running


def test_one_atlas_candidate_when_alone() -> None:
    """One atlas candidate is chosen when alone with free=1 and workers=4."""
    ready = [task("atlas-1")]
    running = [
        task("running-1", state="running"),
        task("running-2", state="running"),
        task("running-3", state="running"),
    ]
    original_ready = list(ready)
    original_running = list(running)
    result = directed.pick(ready, running, free=1, workers=4, by_id={}, choose=choose)
    assert len(result) == 1
    assert result[0]["id"] == "atlas-1"
    assert ready == original_ready
    assert running == original_running


def test_at_most_one_from_mixed_selection() -> None:
    """At most one is chosen from a mixed ordinary/atlas selection with free=1."""
    ready = [task("ordinary-1"), task("atlas-1")]
    running = [
        task("running-1", state="running"),
        task("running-2", state="running"),
        task("running-3", state="running"),
    ]
    original_ready = list(ready)
    original_running = list(running)
    result = directed.pick(ready, running, free=1, workers=4, by_id={}, choose=choose)
    assert len(result) == 1
    # Atlas candidate takes the last (and only) place when workers >= SHARE_FROM
    assert result[0]["id"] == "atlas-1"
    assert ready == original_ready
    assert running == original_running


def test_atlas_running_blocks_atlas_last_seat() -> None:
    """With one atlas task already running, only ordinary tasks can use the last seat."""
    ready = [task("ordinary-1"), task("atlas-1")]
    running = [
        task("running-1", state="running"),
        task("running-2", state="running"),
        task("atlas-running", state="running"),
    ]
    original_ready = list(ready)
    original_running = list(running)
    result = directed.pick(ready, running, free=1, workers=4, by_id={}, choose=choose)
    assert len(result) == 1
    # Atlas candidate is blocked because an atlas task is already running
    assert result[0]["id"] == "ordinary-1"
    assert ready == original_ready
    assert running == original_running


def test_no_starts_when_free_is_zero() -> None:
    """No starts with free=0 regardless of ready tasks."""
    ready = [task("ordinary-1"), task("atlas-1")]
    running: list[dict[str, Any]] = []
    original_ready = list(ready)
    result = directed.pick(ready, running, free=0, workers=4, by_id={}, choose=choose)
    assert result == []
    assert ready == original_ready
