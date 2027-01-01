"""Tests for slot sharing between ordinary and Atlas-directed tasks.

Verifies that the supervisor claims at most one directed task at a time,
prefers ordinary tasks, and that a plain-choose implementation fails the
directed-priority rule.
"""

import importlib.util
import itertools
import threading
import unittest.mock
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def _make_tasks(q: Any, ordinary_ids: list[str], directed_ids: list[str]) -> None:
    """Write spec files for ordinary and directed tasks and ingest them."""
    inbox = q.root / "inbox"
    for tid in ordinary_ids:
        spec = f"---\nid: {tid}\ndata_class: public\nminutes: 1\n---\n# {tid}\n"
        (inbox / f"{tid}.md").write_text(spec)
    for tid in directed_ids:
        spec = f"---\nid: {tid}\ndata_class: public\nminutes: 1\n---\n# {tid}\n"
        (inbox / f"{tid}.md").write_text(spec)
    q.ingest()


def _put(q: Any, task_id: str, state: str, **extra: Any) -> None:
    """Change a task's state via queue.save."""
    q.save(q.load(task_id) | {"state": state} | extra, "test")


def _claim_wrapper(q: Any, events: list[tuple[str, str]], lock: threading.Lock) -> Any:
    """Return a wrapper around q.claim that appends to a single ordered event list."""
    original_claim = q.claim

    def wrapper(task: dict[str, Any], worker: int | None = None) -> dict[str, Any]:
        with lock:
            events.append(("claim", task["id"]))
        return original_claim(task, worker)

    return wrapper


def _finish_wrapper(q: Any, events: list[tuple[str, str]], lock: threading.Lock) -> Any:
    """Return a wrapper around q.finish that appends to a single ordered event list."""
    original_finish = q.finish

    def wrapper(task: dict[str, Any], outcome: dict[str, Any]) -> None:
        with lock:
            events.append(("finish", task["id"]))
        return original_finish(task, outcome)

    return wrapper


def _replay_events(
    events: list[tuple[str, str]], directed_ids: list[str]
) -> tuple[set[str], set[str], set[str]]:
    """Replay ordered event list and return claimed, finished, active_directed.

    Asserts that each task is claimed at most once, finishes only after
    claiming, and at most one directed task is active at a time.
    """
    claimed_ids: set[str] = set()
    finished_ids: set[str] = set()
    active_directed: set[str] = set()

    for event_type, tid in events:
        if event_type == "claim":
            assert tid not in claimed_ids, f"Task {tid} claimed more than once"
            claimed_ids.add(tid)
            if tid in directed_ids:
                active_directed.add(tid)
                assert len(active_directed) <= 1, (
                    f"Two directed tasks active simultaneously: {active_directed}"
                )
        elif event_type == "finish":
            assert tid in claimed_ids, f"Task {tid} finished without being claimed"
            finished_ids.add(tid)
            if tid in active_directed:
                active_directed.discard(tid)

    return claimed_ids, finished_ids, active_directed


def test_supervise_two_directed_at_most_one_at_a_time(tmp_path: Path) -> None:
    """With 4 workers, 6 ordinary and 2 distinct directed tasks, at most one directed runs.

    All 8 tasks are claimed exactly once. Exactly one directed task appears in the
    first four claims. Across the whole run at most one directed task is active.
    Every task ends in ``review``.
    """
    ordinary_ids = [f"ready-{i}" for i in range(6)]
    directed_ids = ["atlas-red-1c", "atlas-blue-1c"]
    all_ids = ordinary_ids + directed_ids

    q = tq.Queue(tmp_path / "q")
    _make_tasks(q, ordinary_ids, directed_ids)

    # Mark directed tasks as pending so they are eligible
    for tid in directed_ids:
        _put(q, tid, "pending")
    # Make all tasks eligible
    for tid in all_ids:
        task = q.load(tid)
        if not task.get("depends_on"):
            _put(q, tid, "pending")

    events: list[tuple[str, str]] = []
    lock = threading.Lock()

    def runner(task: dict[str, Any], base: str, queue: Any) -> dict[str, Any]:
        return {"ok": True, "branch": "local/" + task["id"]}

    q.claim = _claim_wrapper(q, events, lock)
    q.finish = _finish_wrapper(q, events, lock)

    # Patch time so the supervisor loop finishes quickly
    with (
        unittest.mock.patch("time.monotonic", side_effect=itertools.count(1.0)),
        unittest.mock.patch("time.sleep", return_value=None),
    ):
        tq.supervise(q, workers=4, runner=runner, idle_poll_s=0.01)

    # Replay the ordered event list to verify constraints
    claimed_ids, finished_ids, _ = _replay_events(events, directed_ids)

    # All 8 claimed exactly once
    assert claimed_ids == set(all_ids)

    # All tasks finished
    assert finished_ids == set(all_ids)

    # Exactly one directed in the first four claims
    first_four_claims = [tid for et, tid in events[:4] if et == "claim"]
    first_four_directed = [tid for tid in first_four_claims if tid in directed_ids]
    assert len(first_four_directed) == 1, (
        f"Expected exactly one directed in first four claims, got {len(first_four_directed)}: "
        f"{first_four_claims}"
    )

    # All tasks end in review
    for tid in all_ids:
        assert q.load(tid)["state"] == "review", f"Task {tid} is {q.load(tid)['state']}"


def test_two_workers_prefer_ordinary_over_directed(tmp_path: Path) -> None:
    """With 2 workers, all pending ordinary tasks are chosen before directed ones."""
    ordinary_ids = [f"ready-{i}" for i in range(4)]
    directed_ids = ["atlas-red-1c", "atlas-blue-1c"]
    all_ids = ordinary_ids + directed_ids

    q = tq.Queue(tmp_path / "q")
    _make_tasks(q, ordinary_ids, directed_ids)

    for tid in directed_ids:
        _put(q, tid, "pending")
    for tid in all_ids:
        task = q.load(tid)
        if not task.get("depends_on"):
            _put(q, tid, "pending")

    events: list[tuple[str, str]] = []
    lock = threading.Lock()

    def runner(task: dict[str, Any], base: str, queue: Any) -> dict[str, Any]:
        return {"ok": True, "branch": "local/" + task["id"]}

    q.claim = _claim_wrapper(q, events, lock)

    with (
        unittest.mock.patch("time.monotonic", side_effect=itertools.count(1.0)),
        unittest.mock.patch("time.sleep", return_value=None),
    ):
        tq.supervise(q, workers=2, runner=runner, idle_poll_s=0.01)

    # Use only q.claim for claim_order (the fake runner no longer appends)
    claim_order = [tid for et, tid in events if et == "claim"]

    # All tasks claimed exactly once
    for tid in all_ids:
        assert claim_order.count(tid) == 1, f"Task {tid} claimed {claim_order.count(tid)} times"

    # First claims should be ordinary tasks, not directed
    assert claim_order[0] in ordinary_ids
    assert claim_order[1] in ordinary_ids

    # All directed tasks should come after all ordinary tasks in the claim order
    directed_in_order = [tid for tid in claim_order if tid in directed_ids]
    if directed_in_order:
        last_ordinary = max(claim_order.index(tid) for tid in ordinary_ids)
        first_directed = min(claim_order.index(tid) for tid in directed_ids)
        assert first_directed > last_ordinary, (
            f"Directed task claimed before all ordinary: {claim_order}"
        )


def test_plain_choose_fails_directed_test(tmp_path: Path) -> None:
    """A mutating implementation using plain choose without directed.pick must fail.

    This test verifies that if we replace directed.pick with plain choose,
    the "at most one directed at a time" property is violated.
    """
    ordinary_ids = [f"ready-{i}" for i in range(6)]
    directed_ids = ["atlas-red-1c", "atlas-blue-1c"]
    all_ids = ordinary_ids + directed_ids

    q = tq.Queue(tmp_path / "q")
    _make_tasks(q, ordinary_ids, directed_ids)

    for tid in directed_ids:
        _put(q, tid, "pending")
    for tid in all_ids:
        task = q.load(tid)
        if not task.get("depends_on"):
            _put(q, tid, "pending")

    events: list[tuple[str, str]] = []
    lock = threading.Lock()

    def runner(task: dict[str, Any], base: str, queue: Any) -> dict[str, Any]:
        return {"ok": True, "branch": "local/" + task["id"]}

    # Replace directed.pick with plain choose to simulate a broken implementation

    def broken_pick(
        ready: list[Any], running: list[Any], free: int, workers: int, by_id: Any, choose_fn: Any
    ) -> list[Any]:
        """Plain choose without directed awareness - the broken implementation."""
        return choose_fn(list(ready), list(running), free)

    q.claim = _claim_wrapper(q, events, lock)

    with (
        unittest.mock.patch("time.monotonic", side_effect=itertools.count(1.0)),
        unittest.mock.patch("time.sleep", return_value=None),
        unittest.mock.patch.object(tq.directed, "pick", broken_pick),
    ):
        tq.supervise(q, workers=4, runner=runner, idle_poll_s=0.01)

    # Use only the true q.claim order
    claim_order = [tid for et, tid in events if et == "claim"]

    # With broken pick, both directed tasks may be claimed in the first batch
    # This should violate the "at most one directed in first four" rule
    first_four_directed = [tid for tid in claim_order[:4] if tid in directed_ids]
    assert len(first_four_directed) > 1, (
        "Broken pick should allow multiple directed tasks; test setup may need adjustment"
    )
