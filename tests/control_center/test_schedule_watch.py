"""Tests for schedule_watch module."""

import asyncio
from contextlib import suppress
from unittest.mock import MagicMock

import pytest

from control_center.contract.status import Job, ScheduleOverview, StatusLabel
from control_center.schedule_watch import running_jobs, watch_schedule


def _make_overview(jobs: list[Job]) -> ScheduleOverview:
    return ScheduleOverview(
        now="2025-01-01T00:00:00Z",
        lock=StatusLabel(status="healthy", label="ok"),
        quiet_hours="",
        jobs=jobs,
    )


def _job(id: str, status: str) -> Job:
    return Job(
        id=id,
        name=id,
        when="daily",
        next_run="2025-01-02T00:00:00Z",
        last_run=StatusLabel(status=status, label=status),
        heavy=False,
        paused=False,
    )


class TestRunningJobs:
    """Tests for the running_jobs function."""

    def test_empty(self):
        """No jobs means no running jobs."""
        assert running_jobs(_make_overview([])) == frozenset()

    def test_in_progress(self):
        """Jobs with in_progress status are returned."""
        jobs = [_job("a", "in_progress"), _job("b", "in_progress")]
        assert running_jobs(_make_overview(jobs)) == frozenset({"a", "b"})

    def test_paused_but_running_counts(self):
        """Paused jobs that are in_progress are still returned."""
        jobs = [
            _job("a", "in_progress"),
            Job(
                id="b",
                name="b",
                when="daily",
                next_run="2025-01-02T00:00:00Z",
                last_run=StatusLabel(status="in_progress", label="running"),
                heavy=False,
                paused=True,
            ),
        ]
        assert running_jobs(_make_overview(jobs)) == frozenset({"a", "b"})

    def test_ignores_failed(self):
        """Failed jobs are ignored."""
        jobs = [_job("a", "problem")]
        assert running_jobs(_make_overview(jobs)) == frozenset()

    def test_ignores_never_run(self):
        """Never-run jobs are ignored."""
        jobs = [_job("a", "neutral")]
        assert running_jobs(_make_overview(jobs)) == frozenset()


class TestWatchSchedule:
    """Tests for the watch_schedule coroutine."""

    def _run(self, coro):
        """Run the coroutine, letting CancelledError propagate."""
        with suppress(asyncio.CancelledError):
            asyncio.run(coro)

    def test_no_then_one_then_none(self):
        """No running job, then one, then none: exactly two events."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                _make_overview([]),
                _make_overview([_job("a", "in_progress")]),
                _make_overview([]),
                asyncio.CancelledError(),
            ]
        )
        self._run(watch_schedule(read, calls.append, seconds=0))
        assert calls == ["schedule", "schedule"]

    def test_same_set_three_times(self):
        """The same running set three times: no event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                _make_overview([_job("a", "in_progress")]),
                _make_overview([_job("a", "in_progress")]),
                _make_overview([_job("a", "in_progress")]),
                asyncio.CancelledError(),
            ]
        )
        self._run(watch_schedule(read, calls.append, seconds=0))
        assert calls == []

    def test_one_ends_one_starts(self):
        """One job ends as another starts between two reads: one event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                _make_overview([_job("a", "in_progress")]),
                _make_overview([_job("b", "in_progress")]),
                asyncio.CancelledError(),
            ]
        )
        self._run(watch_schedule(read, calls.append, seconds=0))
        assert calls == ["schedule"]

    def test_raise_between_equal_sets(self):
        """A read that raises between two equal sets: no event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                _make_overview([_job("a", "in_progress")]),
                RuntimeError("fail"),
                _make_overview([_job("a", "in_progress")]),
                asyncio.CancelledError(),
            ]
        )
        self._run(watch_schedule(read, calls.append, seconds=0))
        assert calls == []

    def test_raise_between_different_sets(self):
        """A read that raises between two different sets: one event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                _make_overview([_job("a", "in_progress")]),
                RuntimeError("fail"),
                _make_overview([_job("b", "in_progress")]),
                asyncio.CancelledError(),
            ]
        )
        self._run(watch_schedule(read, calls.append, seconds=0))
        assert calls == ["schedule"]

    def test_first_read_raises(self):
        """The first read raises and the second finds a running job: no event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                RuntimeError("fail"),
                _make_overview([_job("a", "in_progress")]),
                asyncio.CancelledError(),
            ]
        )
        self._run(watch_schedule(read, calls.append, seconds=0))
        assert calls == []

    def test_running_jobs_includes_paused_in_progress(self):
        """running_jobs includes paused jobs that are in_progress."""
        jobs = [
            _job("a", "in_progress"),
            Job(
                id="b",
                name="b",
                when="daily",
                next_run="2025-01-02T00:00:00Z",
                last_run=StatusLabel(status="in_progress", label="running"),
                heavy=False,
                paused=True,
            ),
            _job("c", "problem"),
            _job("d", "neutral"),
            _job("e", "healthy"),
        ]
        # "a" and "b" should be in the set; c, d, e are not in_progress
        result = running_jobs(_make_overview(jobs))
        assert result == frozenset({"a", "b"})

    def test_sleeps_after_failed_reads(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """With seconds=7 and two failed reads then success then CancelledError.

        asyncio.sleep is called three times with 7.
        """
        sleep_args: list[float] = []

        async def fake_sleep(seconds: float) -> None:
            sleep_args.append(seconds)

        monkeypatch.setattr("control_center.schedule_watch.asyncio.sleep", fake_sleep)

        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                RuntimeError("fail"),
                RuntimeError("fail"),
                _make_overview([_job("a", "in_progress")]),
                asyncio.CancelledError(),
            ]
        )

        with suppress(asyncio.CancelledError):
            asyncio.run(watch_schedule(read, calls.append, seconds=7))

        assert sleep_args == [7, 7, 7]
