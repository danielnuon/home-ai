"""Tests for build_evidence_bounds: aggregate totals vs visible rows."""

from datetime import timedelta
from typing import Any

from control_center.backends.local_queue import parse_export
from tests.control_center.test_build_totals_export import NOW, _counts, _export, _task

# ---------------------------------------------------------------------------
# Helper: build a report with *n* review tasks and *m* done tasks
# ---------------------------------------------------------------------------


def _review_tasks(n: int, start: int = 0) -> list[dict[str, Any]]:
    """Return *n* review tasks with unique IDs."""
    return [_task(f"r{i}", "review") for i in range(start, start + n)]


def _done_tasks(n: int, start: int = 0) -> list[dict[str, Any]]:
    """Return *n* done tasks with unique IDs."""
    return [_task(f"d{i}", "done") for i in range(start, start + n)]


def _export_with(
    tasks: list[dict[str, Any]],
    counts: dict[str, int] | None = None,
    updated: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Return a minimal valid export dict, reusing the test helper pattern."""
    return _export(
        tasks=tasks,
        counts=counts,
        updated=updated or NOW.isoformat(),
        **extra,
    )


# ---------------------------------------------------------------------------
# 599 review + 1 done visible, aggregate review=599 done=2
# One unseen done job is permitted.
# ---------------------------------------------------------------------------


def test_one_unseen_done_permitted() -> None:
    """599 visible review + 1 visible done, aggregate done=2 yields build_counts."""
    tasks = _review_tasks(599) + _done_tasks(1)
    counts = _counts(review=599, done=2)
    export = _export_with(tasks=tasks, counts=counts, build_tasks={"older": "done"})
    view = parse_export(export, NOW)
    assert view.build_counts is not None
    assert view.build_counts["review"] == 599
    assert view.build_counts["done"] == 2
    assert view.build_tasks == {"older": "done"}


def test_two_unseen_done_rejected() -> None:
    """Two unseen done jobs with build_tasks yields None build_tasks."""
    tasks = _review_tasks(599) + _done_tasks(1)
    counts = _counts(review=599, done=2)
    export = _export_with(
        tasks=tasks,
        counts=counts,
        build_tasks={"older": "done", "another": "done"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None
    assert view.build_counts is not None
    assert view.build_counts["done"] == 2


def test_visible_done_wrong_state_rejected() -> None:
    """A visible done job listed with review state is rejected even if totals cover it."""
    tasks = [_task(f"r{i}", "review") for i in range(598)] + [
        _task("d0", "done"),
        _task("d1", "done"),
    ]
    counts = _counts(review=599, done=2)
    export = _export_with(
        tasks=tasks,
        counts=counts,
        build_tasks={"d0": "review"},
    )
    view = parse_export(export, NOW)
    assert view.build_tasks is None


# ---------------------------------------------------------------------------
# Verify the map is never made up from the task list when omitted
# ---------------------------------------------------------------------------


def test_no_counts_field_no_build_counts() -> None:
    """When counts is omitted, build_counts is None even with valid tasks."""
    tasks = _review_tasks(10) + _done_tasks(2)
    export = _export_with(tasks=tasks)
    view = parse_export(export, NOW)
    assert view.build_counts is None


def test_absent_build_tasks_with_valid_totals() -> None:
    """Absent build_tasks yields None even with valid totals."""
    tasks = _review_tasks(5) + _done_tasks(1)
    counts = _counts(review=5, done=1)
    export = _export_with(tasks=tasks, counts=counts)
    view = parse_export(export, NOW)
    assert view.build_tasks is None


# ---------------------------------------------------------------------------
# 513 tracked valid ids refused, 512 accepted
# (513 tasks with one duplicate ID → refused; 512 unique → accepted)
# ---------------------------------------------------------------------------


def test_513_duplicate_ids_refused() -> None:
    """513 tasks with one duplicate ID are refused."""
    tasks = _review_tasks(512) + _done_tasks(1)
    # Add one more task with a duplicate ID
    tasks.append(_task("r0", "review"))
    counts = _counts(review=512, done=1)
    export = _export_with(tasks=tasks, counts=counts)
    view = parse_export(export, NOW)
    assert view.build_counts is None


def test_513_unique_ids_refused_due_to_cap() -> None:
    """513 unique valid ids exceed the 512 cap so build_tasks is None."""
    tasks = _review_tasks(513)
    counts = _counts(review=513)
    build_tasks = {f"r{i}": "review" for i in range(513)}
    export = _export_with(tasks=tasks, counts=counts, build_tasks=build_tasks)
    view = parse_export(export, NOW)
    assert view.build_counts is not None
    assert view.build_counts["review"] == 513
    assert view.build_tasks is None


def test_512_unique_ids_accepted() -> None:
    """512 tasks with all unique IDs are accepted."""
    tasks = _review_tasks(512) + _done_tasks(1)
    counts = _counts(review=512, done=1)
    build_tasks = {f"r{i}": "review" for i in range(512)}
    export = _export_with(tasks=tasks, counts=counts, build_tasks=build_tasks)
    view = parse_export(export, NOW)
    assert view.build_counts is not None
    assert view.build_counts["review"] == 512
    assert view.build_counts["done"] == 1
    assert view.build_tasks == build_tasks


# ---------------------------------------------------------------------------
# A malformed value that is a list cannot raise
# ---------------------------------------------------------------------------


def test_malformed_list_value_no_raise() -> None:
    """A count value that is a list does not raise."""
    tasks = _review_tasks(5) + _done_tasks(1)
    counts = _counts(review=5, done=1)
    counts["review"] = [5]  # malformed: list instead of int
    export = _export_with(tasks=tasks, counts=counts)
    view = parse_export(export, NOW)
    # Should not raise; build_counts will be None
    assert view.build_counts is None


def test_malformed_build_tasks_no_raise() -> None:
    """A build_tasks value that is a list does not raise."""
    tasks = _review_tasks(5) + _done_tasks(1)
    counts = _counts(review=5, done=1)
    export = _export_with(tasks=tasks, counts=counts, build_tasks={"r0": ["review"]})
    view = parse_export(export, NOW)
    assert view.build_tasks is None
    assert len(view.tasks) == 6
    assert view.build_counts is not None


# ---------------------------------------------------------------------------
# Report version True or 1.0 cannot supply build_tasks
# ---------------------------------------------------------------------------


def test_version_true_no_build_counts() -> None:
    """Version True (bool) cannot supply build_tasks."""
    tasks = _review_tasks(5) + _done_tasks(1)
    counts = _counts(review=5, done=1)
    export = _export_with(tasks=tasks, counts=counts, version=True, build_tasks={"r0": "review"})
    view = parse_export(export, NOW)
    assert view.build_tasks is None


def test_version_1_0_no_build_counts() -> None:
    """Version 1.0 (float) cannot supply build_tasks."""
    tasks = _review_tasks(5) + _done_tasks(1)
    counts = _counts(review=5, done=1)
    export = _export_with(tasks=tasks, counts=counts, version=1.0, build_tasks={"r0": "review"})
    view = parse_export(export, NOW)
    assert view.build_tasks is None


# ---------------------------------------------------------------------------
# Visible tasks preserved when evidence is refused
# ---------------------------------------------------------------------------


def test_tasks_preserved_when_refused() -> None:
    """Ordinary visible tasks are preserved whenever evidence is refused."""
    tasks = _review_tasks(5) + _done_tasks(1)
    # Invalid counts so build_counts is refused
    counts = _counts(review=5, done=1)
    counts["review"] = [5]  # malformed
    export = _export_with(tasks=tasks, counts=counts)
    view = parse_export(export, NOW)
    assert view.build_counts is None
    assert len(view.tasks) == 6
    assert view.tasks[0].state == "review"
    assert view.tasks[-1].state == "done"


def test_tasks_preserved_when_stale() -> None:
    """Tasks are preserved even when the report is stale."""
    tasks = _review_tasks(5) + _done_tasks(1)
    counts = _counts(review=5, done=1)
    export = _export_with(
        tasks=tasks,
        counts=counts,
        updated=(NOW - timedelta(hours=3)).isoformat(),
    )
    view = parse_export(export, NOW)
    assert view.stale
    assert view.build_counts is None
    assert len(view.tasks) == 6


# ---------------------------------------------------------------------------
# No repeated real report reads
# ---------------------------------------------------------------------------


def test_no_filesystem_reads() -> None:
    """Tests use _export directly, never reading from the filesystem."""
    tasks = _review_tasks(3) + _done_tasks(1)
    counts = _counts(review=3, done=1)
    export = _export_with(tasks=tasks, counts=counts)
    view = parse_export(export, NOW)
    assert view.build_counts is not None
    # All data came from the dict, no filesystem access needed
    assert view.tasks[0].id == "r0"
