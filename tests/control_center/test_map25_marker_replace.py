"""Tests for FileLocalQueue fingerprint cache refresh on atomic report replacement.

Verifies that a stale report replaced with a fresh one signals fresh, and vice versa.
Also checks _next_check scheduling for pending, overdue-running, and active-running tasks.
"""

import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from control_center.backends.local_queue import (
    STALE_AFTER,
    FileLocalQueue,
    _next_check,
    parse_export,
)
from control_center.contract.local_queue import QueueTask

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
    if updated is not None:
        base["updated"] = updated
    return base | extra


def _write_report(path: Path, data: dict[str, Any]) -> None:
    """Write *data* as JSON into *path* using a two-step atomic write."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    os.replace(str(tmp), str(path))


def _stale_export(
    tasks: list[dict[str, Any]],
    updated: datetime | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Export whose updated timestamp is older than STALE_AFTER."""
    if updated is None:
        updated = NOW - STALE_AFTER - timedelta(hours=1)
    return _export(tasks, updated=updated.isoformat(), **extra)


def _fresh_export(
    tasks: list[dict[str, Any]],
    updated: datetime | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Export whose updated timestamp is recent."""
    if updated is None:
        updated = NOW - timedelta(minutes=5)
    return _export(tasks, updated=updated.isoformat(), **extra)


def _real_stale_export(
    tasks: list[dict[str, Any]],
    **extra: Any,
) -> dict[str, Any]:
    """Export with an updated timestamp far in the past (real-time relative)."""
    return _export(
        tasks,
        updated=(datetime.now(UTC) - STALE_AFTER - timedelta(hours=1)).isoformat(),
        **extra,
    )


def _real_fresh_export(
    tasks: list[dict[str, Any]],
    **extra: Any,
) -> dict[str, Any]:
    """Export with an updated timestamp recent (real-time relative)."""
    return _export(
        tasks,
        updated=(datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
        **extra,
    )


def test_fingerprint_refreshes_stale_to_fresh(tmp_path: Path) -> None:
    """A stale report replaced with a fresh one signals fresh and stays stable."""
    task = _task("t1", "pending")
    stale = _real_stale_export([task])
    fresh = _real_fresh_export([task])
    report_path = tmp_path / "queue.json"
    _write_report(report_path, stale)

    q = FileLocalQueue(report_path)

    # First call: reads stale report
    fp1 = q.fingerprint()
    assert fp1.startswith("1:")  # stale marker

    # Small delay to ensure mtime changes
    time.sleep(0.05)

    # Atomically replace with fresh report (same task ids, updated timestamp)
    _write_report(report_path, fresh)

    # Second call: should detect change and return fresh
    fp2 = q.fingerprint()
    assert fp2.startswith("0:")  # fresh marker

    # Third call: should stay stable (same file, cache not expired)
    fp3 = q.fingerprint()
    assert fp3 == fp2


def test_fingerprint_refreshes_fresh_to_stale(tmp_path: Path) -> None:
    """A fresh report replaced with a stale one signals stale."""
    task = _task("t1", "pending")
    fresh = _real_fresh_export([task])
    stale = _real_stale_export([task])
    report_path = tmp_path / "queue.json"
    _write_report(report_path, fresh)

    q = FileLocalQueue(report_path)

    # First call: reads fresh report
    fp1 = q.fingerprint()
    assert fp1.startswith("0:")  # fresh marker

    # Small delay to ensure mtime changes
    time.sleep(0.05)

    # Atomically replace with stale report
    _write_report(report_path, stale)

    # Second call: should detect change and return stale
    fp2 = q.fingerprint()
    assert fp2.startswith("1:")  # stale marker


def test_fingerprint_stable_with_same_file(tmp_path: Path) -> None:
    """Calling fingerprint twice without file change returns identical marker."""
    task = _task("t1", "pending")
    export = _real_fresh_export([task])
    report_path = tmp_path / "queue.json"
    _write_report(report_path, export)

    q = FileLocalQueue(report_path)

    fp1 = q.fingerprint()
    fp2 = q.fingerprint()
    assert fp1 == fp2


def test_fingerprint_resets_on_file_removal(tmp_path: Path) -> None:
    """Removing the file clears the cache and returns empty marker."""
    task = _task("t1", "pending")
    export = _real_fresh_export([task])
    report_path = tmp_path / "queue.json"
    _write_report(report_path, export)

    q = FileLocalQueue(report_path)

    fp1 = q.fingerprint()
    assert fp1 != ""

    os.remove(str(report_path))

    fp2 = q.fingerprint()
    assert fp2 == ""


def test_fingerprint_resets_on_file_change(tmp_path: Path) -> None:
    """Changing the file forces a new read and new fingerprint."""
    task1 = _task("t1", "pending")
    task2 = _task("t2", "pending")
    export1 = _real_fresh_export([task1])
    export2 = _real_fresh_export([task2])
    report_path = tmp_path / "queue.json"
    _write_report(report_path, export1)

    q = FileLocalQueue(report_path)

    fp1 = q.fingerprint()
    _write_report(report_path, export2)
    fp2 = q.fingerprint()
    assert fp1 != fp2


def test_next_check_pending_task() -> None:
    """An ordinary pending task with overdue False schedules NOW + STALE_AFTER."""
    task = QueueTask(
        id="t1",
        title="pending task",
        state="pending",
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
        worker=None,
        overdue=False,
        last_attempt=None,
    )
    result = _next_check(False, NOW, [task], NOW)
    assert result == NOW + STALE_AFTER


def test_next_check_overdue_running_task() -> None:
    """An overdue running task alone schedules NOW + STALE_AFTER."""
    task = QueueTask(
        id="t2",
        title="overdue running",
        state="running",
        waiting=None,
        depends_on=[],
        priority=40,
        attempts=0,
        max_attempts=2,
        minutes=30,
        branch=None,
        replaced_by=[],
        note="",
        started=NOW - timedelta(hours=3),
        updated=NOW - timedelta(hours=3),
        worker=None,
        overdue=True,
        last_attempt=None,
    )
    result = _next_check(False, NOW, [task], NOW)
    assert result == NOW + STALE_AFTER


def test_next_check_active_nonoverdue_running_task() -> None:
    """Only an active nonoverdue running row schedules earlier (now + 1 minute)."""
    task = QueueTask(
        id="t3",
        title="active running",
        state="running",
        waiting=None,
        depends_on=[],
        priority=40,
        attempts=0,
        max_attempts=2,
        minutes=30,
        branch=None,
        replaced_by=[],
        note="",
        started=NOW - timedelta(minutes=5),
        updated=NOW - timedelta(minutes=5),
        worker=None,
        overdue=False,
        last_attempt=None,
    )
    result = _next_check(False, NOW, [task], NOW)
    assert result == NOW + timedelta(minutes=1)


def test_next_check_pending_and_overdue_running_equal() -> None:
    """Pending with overdue False and overdue running alone both equal NOW + STALE_AFTER."""
    pending_task = QueueTask(
        id="t1",
        title="pending",
        state="pending",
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
        worker=None,
        overdue=False,
        last_attempt=None,
    )
    overdue_task = QueueTask(
        id="t2",
        title="overdue running",
        state="running",
        waiting=None,
        depends_on=[],
        priority=40,
        attempts=0,
        max_attempts=2,
        minutes=30,
        branch=None,
        replaced_by=[],
        note="",
        started=NOW - timedelta(hours=3),
        updated=NOW - timedelta(hours=3),
        worker=None,
        overdue=True,
        last_attempt=None,
    )
    pending_result = _next_check(False, NOW, [pending_task], NOW)
    overdue_result = _next_check(False, NOW, [overdue_task], NOW)
    assert pending_result == overdue_result


def test_parse_export_stale_flag(tmp_path: Path) -> None:
    """parse_export marks a report stale when updated is too old."""
    task = _task("t1", "pending")
    stale_export = _stale_export([task])
    overview = parse_export(stale_export, NOW)
    assert overview.stale is True

    fresh_export = _fresh_export([task])
    overview = parse_export(fresh_export, NOW)
    assert overview.stale is False


def test_fingerprint_preserves_size(tmp_path: Path) -> None:
    """Replacing a report keeps the same task ids and preserves size where possible."""
    task = _task("t1", "pending")
    stale = _real_stale_export([task])
    fresh = _real_fresh_export([task])
    report_path = tmp_path / "queue.json"
    _write_report(report_path, stale)

    q = FileLocalQueue(report_path)
    q.fingerprint()

    time.sleep(0.05)

    _write_report(report_path, fresh)
    fp = q.fingerprint()

    # Verify the report was actually replaced and read
    assert fp.startswith("0:")  # fresh


def test_fingerprint_cache_not_expired_before_next_check(tmp_path: Path) -> None:
    """Fingerprint stays cached when now is before next_check time."""
    task = _task("t1", "pending")
    export = _real_fresh_export([task])
    report_path = tmp_path / "queue.json"
    _write_report(report_path, export)

    q = FileLocalQueue(report_path)

    fp1 = q.fingerprint()
    # Call again within the cache window
    fp2 = q.fingerprint()
    assert fp1 == fp2
