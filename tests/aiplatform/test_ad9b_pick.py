"""Tests for the pick function in directed.py."""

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


def test_four_workers_all_free_five_other_two_directed() -> None:
    """Four workers, all free, five other tasks and two directed ones ready:
    three others and the first directed one, in that order.
    """
    ready = [
        task("a"),
        task("b"),
        task("c"),
        task("d"),
        task("e"),
        task("atlas-1"),
        task("atlas-2"),
    ]
    running: list[dict[str, Any]] = []
    result = directed.pick(ready, running, free=4, workers=4, by_id={}, choose=choose)
    assert len(result) == 4
    assert [t["id"] for t in result] == ["a", "b", "c", "atlas-1"]


def test_directed_running_three_free() -> None:
    """The same with a directed task running and three free: three others."""
    ready = [
        task("a"),
        task("b"),
        task("c"),
        task("d"),
        task("e"),
        task("atlas-1"),
        task("atlas-2"),
    ]
    running = [task("atlas-1", state="running")]
    result = directed.pick(ready, running, free=3, workers=4, by_id={}, choose=choose)
    assert len(result) == 3
    assert [t["id"] for t in result] == ["a", "b", "c"]


def test_one_other_two_directed_four_free() -> None:
    """One other task, two directed, four free: the other one and one directed."""
    ready = [task("a"), task("atlas-1"), task("atlas-2")]
    running: list[dict[str, Any]] = []
    result = directed.pick(ready, running, free=4, workers=4, by_id={}, choose=choose)
    assert len(result) == 2
    assert [t["id"] for t in result] == ["a", "atlas-1"]


def test_two_workers_directed_starts_only_when_fewer_others() -> None:
    """Two workers: a directed task starts only when fewer others are ready than workers are free."""
    # 0 others ready, 1 directed, free=2: directed starts
    ready0 = [task("atlas-1")]
    result = directed.pick(ready0, [], free=2, workers=2, by_id={}, choose=choose)
    assert result == [task("atlas-1")]

    # 1 other ready, 1 directed, free=2: both start
    ready1 = [task("a"), task("atlas-1")]
    result = directed.pick(ready1, [], free=2, workers=2, by_id={}, choose=choose)
    assert [t["id"] for t in result] == ["a", "atlas-1"]

    # 2 others ready, 1 directed, free=2: no directed (workers < SHARE_FROM)
    ready2 = [task("a"), task("b"), task("atlas-1")]
    result = directed.pick(ready2, [], free=2, workers=2, by_id={}, choose=choose)
    assert [t["id"] for t in result] == ["a", "b"]

    # 3 others ready, 1 directed, free=2: no directed
    ready3 = [task("a"), task("b"), task("c"), task("atlas-1")]
    result = directed.pick(ready3, [], free=2, workers=2, by_id={}, choose=choose)
    assert [t["id"] for t in result] == ["a", "b"]


def test_free_zero_or_less() -> None:
    """free 0 or less gives [] and choose isn't called."""
    ready = [task("a"), task("atlas-1")]
    called = False

    def choose_called(ready, running, free):  # noqa: ARG001
        nonlocal called
        called = True
        return []

    result = directed.pick(ready, [], free=0, workers=4, by_id={}, choose=choose_called)
    assert result == []
    assert not called

    result = directed.pick(ready, [], free=-1, workers=4, by_id={}, choose=choose_called)
    assert result == []
    assert not called


def test_choose_never_sees_directed_and_gets_whole_running() -> None:
    """choose never sees a directed task in its first argument, and gets the whole running."""
    ready = [task("a"), task("b"), task("atlas-1"), task("c")]
    running = [task("r1"), task("r2")]
    chosen_ready: list[dict[str, Any]] = []
    chosen_running: list[dict[str, Any]] = []

    def track_choose(ready, running, free):  # noqa: ARG001
        nonlocal chosen_ready, chosen_running
        chosen_ready = list(ready)
        chosen_running = list(running)
        return list(ready)[:free]

    directed.pick(ready, running, free=4, workers=4, by_id={}, choose=track_choose)
    # chosen_ready should not contain the directed task
    assert not any(t["id"] == "atlas-1" for t in chosen_ready)
    # chosen_running should be the whole running list
    assert [t["id"] for t in chosen_running] == ["r1", "r2"]


def test_lists_unchanged() -> None:
    """The lists passed in are unchanged."""
    ready = [task("a"), task("b"), task("atlas-1")]
    running = [task("r1")]
    ready_copy = [dict(t) for t in ready]
    running_copy = [dict(t) for t in running]

    directed.pick(ready, running, free=4, workers=4, by_id={}, choose=choose)
    assert [dict(t) for t in ready] == ready_copy
    assert [dict(t) for t in running] == running_copy
