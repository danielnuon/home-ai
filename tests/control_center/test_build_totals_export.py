"""Tests for build_counts field on LocalQueueOverview in parse_export."""

from datetime import UTC, datetime, timedelta
from typing import Any

from control_center.backends.local_queue import MAX_TASKS, parse_export
from control_center.backends.mock.local_queue import fixture

NOW = datetime(2026, 12, 10, 19, 0, tzinfo=UTC)


def _task(
    task_id: str,
    state: str,
    title: str = "test task",
    **extra: Any,
) -> dict[str, Any]:
    """Return a minimal valid task dict."""
    return {
        "id": task_id,
        "title": title,
        "state": state,
        "waiting": None,
        "depends_on": [],
        "priority": 40,
        "attempts": 0,
        "max_attempts": 2,
        "minutes": 30,
        "branch": None,
        "replaced_by": [],
        "note": "",
        "created": (NOW - timedelta(minutes=300)).isoformat(),
        "started": (NOW - timedelta(minutes=6)).isoformat(),
        "updated": (NOW - timedelta(minutes=5)).isoformat(),
        "last_attempt": None,
    } | extra


def _export(
    tasks: list[dict[str, Any]],
    counts: dict[str, int] | None = None,
    updated: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Return a minimal valid export dict."""
    base: dict[str, Any] = {
        "version": 1,
        "tasks": tasks,
        "events": [],
        "reviews": [],
    }
    if counts is not None:
        base["counts"] = counts
    if updated is not None:
        base["updated"] = updated
    return base | extra


def _counts(
    running: int = 0,
    blocked: int = 0,
    review: int = 0,
    pending: int = 0,
    done: int = 0,
    superseded: int = 0,
    cancelled: int = 0,
) -> dict[str, int]:
    """Return a full counts dict."""
    return {
        "running": running,
        "blocked": blocked,
        "review": review,
        "pending": pending,
        "done": done,
        "superseded": superseded,
        "cancelled": cancelled,
    }


def test_tiny_consistent_report() -> None:
    """A tiny report with one task and matching counts yields build_counts."""
    task = _task("t1", "running")
    export = _export(
        tasks=[task],
        counts=_counts(running=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.available
    assert not view.stale
    assert view.build_counts is not None
    assert view.build_counts == {"done": 0, "review": 0, "running": 1, "pending": 0, "blocked": 0}
    assert view.counts == {"running": 1}


def test_stale_report() -> None:
    """A stale report does not carry build_counts."""
    task = _task("t1", "done")
    export = _export(
        tasks=[task],
        counts=_counts(done=1),
        updated=(NOW - timedelta(hours=3)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.stale
    assert view.build_counts is None


def test_unavailable_empty_report() -> None:
    """An empty report without version does not parse."""
    try:
        parse_export({}, NOW)
        raise AssertionError("should have raised")
    except ValueError:
        pass


def test_future_updated() -> None:
    """A report with a future updated time is stale and has no build_counts."""
    task = _task("t1", "running")
    export = _export(
        tasks=[task],
        counts=_counts(running=1),
        updated=(NOW + timedelta(minutes=10)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.stale
    assert view.build_counts is None


def test_missing_counts() -> None:
    """A report without counts field has no build_counts."""
    task = _task("t1", "running")
    export = _export(
        tasks=[task],
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.available and not view.stale
    assert view.build_counts is None


def test_duplicate_id() -> None:
    """Duplicate task IDs mean no build_counts."""
    task1 = _task("t1", "running")
    task2 = _task("t1", "pending")
    export = _export(
        tasks=[task1, task2],
        counts=_counts(running=1, pending=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    # Two valid tasks but duplicate IDs
    assert view.build_counts is None


def test_invalid_row() -> None:
    """An invalid row is skipped by _tasks; no build_counts when rows are dropped."""
    task1 = _task("t1", "running")
    bad_row = {"id": "bad", "title": "bad"}  # missing state
    export = _export(
        tasks=[task1, bad_row],
        counts=_counts(running=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.build_counts is None


def test_inconsistent_counts() -> None:
    """Counts that do not match visible rows yield no build_counts."""
    task = _task("t1", "running")
    export = _export(
        tasks=[task],
        counts=_counts(running=2),  # reported 2 running, but only 1 visible
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.build_counts is None


def test_real_shaped_window_600_done_from_901() -> None:
    """A real-shaped window: 600 done shown from 901 total."""
    tasks = []
    for i in range(600):
        tasks.append(_task(f"t{i}", "done"))
    reported = _counts(done=901)
    export = _export(
        tasks=tasks,
        counts=reported,
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.build_counts is not None
    assert view.build_counts == {
        "done": 901,
        "review": 0,
        "running": 0,
        "pending": 0,
        "blocked": 0,
    }
    # counts stays the visible histogram
    assert view.counts == {"done": 600}


def test_finished_total_unchanged() -> None:
    """finished_total semantics are unchanged when build_counts is present."""
    task1 = _task("t1", "running")
    task2 = _task("t2", "review")
    export = _export(
        tasks=[task1, task2],
        counts=_counts(running=1, review=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    # finished_total is max of reported finished and visible finished
    assert view.finished_total == 1


def test_counts_stays_visible_histogram() -> None:
    """counts field is always the visible histogram, unaffected by build_counts."""
    task1 = _task("t1", "running")
    task2 = _task("t2", "pending")
    export = _export(
        tasks=[task1, task2],
        counts=_counts(running=1, pending=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.counts == {"running": 1, "pending": 1}


def test_build_counts_none_when_stale_with_no_dropped() -> None:
    """Stale report even with no dropped rows and unique IDs has no build_counts."""
    tasks = [_task(f"t{i}", "done") for i in range(3)]
    export = _export(
        tasks=tasks,
        counts=_counts(done=3),
        updated=(NOW - timedelta(hours=3)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.stale
    assert view.build_counts is None


def test_no_build_counts_with_dropped_rows() -> None:
    """When tasks are dropped due to MAX_TASKS, no build_counts."""
    tasks = [_task(f"t{i}", "running") for i in range(MAX_TASKS + 1)]
    export = _export(
        tasks=tasks,
        counts=_counts(running=MAX_TASKS + 1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.build_counts is None


def test_no_build_counts_with_duplicate_ids() -> None:
    """Duplicate IDs in tasks means no build_counts."""
    task1 = _task("dup1", "running")
    task2 = _task("dup1", "pending")
    export = _export(
        tasks=[task1, task2],
        counts=_counts(running=1, pending=1),
        updated=(NOW - timedelta(minutes=5)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.build_counts is None


def test_empty_fixture_has_build_counts() -> None:
    """The mock fixture produces build_counts when valid."""
    view = parse_export(fixture(NOW), NOW)
    assert view.available and not view.stale
    assert view.build_counts is not None
    # build_counts carries the five full totals
    assert "done" in view.build_counts
    assert "review" in view.build_counts
    assert "running" in view.build_counts
    assert "pending" in view.build_counts
    assert "blocked" in view.build_counts
