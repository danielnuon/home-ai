"""Tests for _next_check in local_queue backend."""

from datetime import UTC, datetime, timedelta

from control_center.backends.local_queue import FUTURE_SLACK, STALE_AFTER, _next_check
from control_center.contract.local_queue import QueueTask

NOW = datetime(2026, 12, 10, 19, 0, tzinfo=UTC)


def _task(task_id: str, state: str) -> QueueTask:
    """Return a minimal QueueTask."""
    return QueueTask(
        id=task_id,
        title="test task",
        state=state,
        waiting=None,
        depends_on=[],
        priority=40,
        attempts=0,
        max_attempts=2,
        minutes=30,
        branch=None,
        replaced_by=[],
        note="",
        started=None,
        updated=None,
        overdue=False,
        last_attempt=None,
    )


def test_future_stale_recovered() -> None:
    """A stale report ten minutes ahead is marked stale NOW but schedules recovery."""
    updated = NOW + timedelta(minutes=10)
    result = _next_check(stale=True, updated=updated, tasks=[], now=NOW)
    assert result == NOW + timedelta(minutes=5)


def test_stale_past_returns_none() -> None:
    """Stale ordinary past timestamp returns None."""
    updated = NOW - timedelta(hours=3)
    result = _next_check(stale=True, updated=updated, tasks=[], now=NOW)
    assert result is None


def test_missing_updated_returns_none() -> None:
    """Missing updated timestamp returns None."""
    result = _next_check(stale=False, updated=None, tasks=[], now=NOW)
    assert result is None


def test_future_normal_schedules_recovery() -> None:
    """A future updated timestamp beyond FUTURE_SLACK schedules recovery."""
    updated = NOW + FUTURE_SLACK + timedelta(minutes=1)
    result = _next_check(stale=False, updated=updated, tasks=[], now=NOW)
    assert result == NOW + timedelta(minutes=1)


def test_past_normal_returns_updated_plus_stale() -> None:
    """A past normal timestamp schedules updated + STALE_AFTER."""
    updated = NOW - timedelta(minutes=5)
    result = _next_check(stale=False, updated=updated, tasks=[], now=NOW)
    assert result == updated + STALE_AFTER


def test_running_job_returns_now_plus_one_minute() -> None:
    """A running job returns now + 1 minute."""
    tasks = [_task("t1", "running")]
    result = _next_check(stale=False, updated=NOW - timedelta(minutes=5), tasks=tasks, now=NOW)
    assert result == NOW + timedelta(minutes=1)
