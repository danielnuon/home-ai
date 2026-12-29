"""Tests for run-freshness: started time rules keep or break a report's freshness."""

from datetime import timedelta
from typing import Any

from control_center.backends.local_queue import parse_export
from tests.control_center.test_build_totals_export import NOW, _counts, _export, _task


def test_started_missing_keeps_report_stale() -> None:
    """A running job with no started field cannot keep the report fresh."""
    task = _task("t1", "running", started=None, minutes=240)
    export = _old_export(tasks=[task], counts=_counts(running=1))
    view = parse_export(export, NOW)
    assert view.stale is True
    assert view.build_counts is None


def test_started_invalid_keeps_report_stale() -> None:
    """A running job with an invalid started string cannot keep the report fresh."""
    task = _task("t1", "running", started="not-a-date", minutes=240)
    export = _old_export(tasks=[task], counts=_counts(running=1))
    view = parse_export(export, NOW)
    assert view.stale is True
    assert view.build_counts is None


def test_started_in_future_keeps_report_stale() -> None:
    """A running job started in the future cannot keep the report fresh."""
    future_started = (NOW + timedelta(hours=1)).isoformat()
    task = _task("t1", "running", started=future_started, minutes=240)
    export = _old_export(tasks=[task], counts=_counts(running=1))
    view = parse_export(export, NOW)
    assert view.stale is True
    assert view.build_counts is None


def test_started_more_than_ten_minutes_after_report_stale() -> None:
    """A running job started more than 10 minutes after the old report is stale."""
    report_time = NOW - timedelta(hours=3)
    started_time = report_time + timedelta(minutes=11)
    task = _task("t1", "running", started=started_time.isoformat(), minutes=240)
    export = _old_export(tasks=[task], counts=_counts(running=1))
    view = parse_export(export, NOW)
    assert view.stale is True
    assert view.build_counts is None


def test_started_at_report_time_gets_grace() -> None:
    """A running job started at report time still receives grace and is fresh."""
    report_time = NOW - timedelta(hours=3)
    task = _task("t1", "running", started=report_time.isoformat(), minutes=240)
    export = _old_export(tasks=[task], counts=_counts(running=1))
    view = parse_export(export, NOW)
    assert view.stale is False
    assert view.build_counts is not None
    assert view.build_counts["running"] == 1


def test_large_minutes_no_crash() -> None:
    """An impossibly large minutes=10**90 is handled without raising."""
    task = _task("t1", "running", minutes=10**90)
    export = _old_export(tasks=[task], counts=_counts(running=1))
    view = parse_export(export, NOW)
    assert view.stale is True
    assert view.build_counts is None


def _old_export(
    tasks: list[dict[str, Any]],
    counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Return an export with updated three hours before NOW."""
    return _export(
        tasks=tasks,
        counts=counts,
        updated=(NOW - timedelta(hours=3)).isoformat(),
    )
