"""Schedule suite (spec 25.1): no overlapping jobs, lock contention, away mode, paused classes."""

import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from aiplatform.operations.lock import MaintenanceLock
from aiplatform.operations.schedule import JobSpec
from aiplatform.operations.scheduler import Conditions, JobRefusedError, RunContext, Scheduler
from aiplatform.operations.store import OpsStore
from tests.aiplatform.conftest import RecordingAudit

T0 = datetime(2026, 12, 6, 7, 0, tzinfo=UTC)  # Saturday 23:00 in Los Angeles


def _spec(job_id: str, at: str | None, **fields: object) -> JobSpec:
    base: dict[str, object] = {
        "id": job_id,
        "name": job_id.title(),
        "section": "12.5",
        "heavy": True,
        "job_class": "background",
        "at": at,
        "days": "daily",
    }
    return JobSpec(**(base | fields))  # type: ignore[arg-type]


class Gate:
    """A runner that blocks until released, to hold a run open."""

    def __init__(self) -> None:
        """Start closed."""
        self.release = threading.Event()
        self.calls = 0

    def __call__(self, _context: RunContext) -> str:
        """Count the call, then wait to be released."""
        self.calls += 1
        self.release.wait(10)
        return "done"


@pytest.fixture
def lock(tmp_path: Path) -> Iterator[MaintenanceLock]:
    """A maintenance lock in a scratch folder."""
    held = MaintenanceLock(tmp_path / "maintenance.lock")
    yield held
    held.release()


def _scheduler(
    specs: list[JobSpec],
    runners: dict[str, object],
    lock: MaintenanceLock,
    conditions: Conditions | None = None,
) -> Scheduler:
    scheduler = Scheduler(
        specs,
        OpsStore(":memory:"),
        runners,  # type: ignore[arg-type]
        lock,
        RecordingAudit(),
        (lambda: conditions) if conditions else Conditions,
    )
    scheduler.start(T0)
    return scheduler


def _outcomes(scheduler: Scheduler, job_id: str) -> list[tuple[str, str]]:
    return [(r.outcome, r.detail) for r in scheduler.store.runs(job_id)]


def test_a_job_runs_once_at_its_time(lock: MaintenanceLock) -> None:
    """Snapshots at 23:30 start at 23:30, once, and record ok."""
    scheduler = _scheduler([_spec("snap", "23:30")], {"snap": lambda _c: "fine"}, lock)
    scheduler.tick(T0 + timedelta(minutes=29))
    assert scheduler.store.runs("snap") == []
    for minute in (30, 30, 31):
        scheduler.tick(T0 + timedelta(minutes=minute))
        scheduler.wait_idle()
    scheduler.tick(T0 + timedelta(minutes=32))
    assert [o for o, _ in _outcomes(scheduler, "snap")] == ["ok"]


def test_no_overlap_a_running_job_is_not_started_again(lock: MaintenanceLock) -> None:
    """A run still going when its next time comes makes that run a logged skip."""
    gate = Gate()
    spec = _spec("sync", None, heavy=False, job_class="personal", every_minutes=5)
    scheduler = _scheduler([spec], {"sync": gate}, lock)
    scheduler.tick(T0 + timedelta(minutes=5))
    scheduler.tick(T0 + timedelta(minutes=10))
    gate.release.set()
    scheduler.wait_idle()
    scheduler.tick(T0 + timedelta(minutes=11))
    assert gate.calls == 1
    assert ("skipped", "previous run still going") in _outcomes(scheduler, "sync")


def test_heavy_jobs_take_the_lock_one_at_a_time_and_skip_after_60_minutes(
    lock: MaintenanceLock,
) -> None:
    """A heavy job waits for the lock, then skips to its next run after 60 minutes."""
    gate = Gate()
    first = _spec("long", "23:30")
    second = _spec("next", "23:45")
    scheduler = _scheduler([first, second], {"long": gate, "next": lambda _c: "ok"}, lock)
    scheduler.tick(T0 + timedelta(minutes=30))
    assert lock.held_by() == "long"
    scheduler.tick(T0 + timedelta(minutes=45))
    assert "next" in scheduler.waiting
    scheduler.tick(T0 + timedelta(minutes=45 + 61))
    assert _outcomes(scheduler, "next") == [("skipped", "maintenance lock held by long for 60 min")]
    gate.release.set()
    scheduler.wait_idle()
    scheduler.tick(T0 + timedelta(minutes=110))
    assert lock.held_by() is None


def test_a_heavy_job_starts_when_the_lock_frees_within_the_hour(lock: MaintenanceLock) -> None:
    """Contention under 60 minutes just delays the second job."""
    gate = Gate()
    scheduler = _scheduler(
        [_spec("long", "23:30"), _spec("next", "23:45")],
        {"long": gate, "next": lambda _c: "ok"},
        lock,
    )
    scheduler.tick(T0 + timedelta(minutes=30))
    scheduler.tick(T0 + timedelta(minutes=45))
    gate.release.set()
    scheduler.wait_idle()
    scheduler.tick(T0 + timedelta(minutes=50))
    scheduler.wait_idle()
    scheduler.tick(T0 + timedelta(minutes=51))
    assert [o for o, _ in _outcomes(scheduler, "next")] == ["ok"]


def test_away_mode_skips_maintenance_but_not_backups(lock: MaintenanceLock) -> None:
    """Away mode (7.5) skips scheduled maintenance; backups keep running."""
    scheduler = _scheduler(
        [_spec("scan", "23:30", job_class="maintenance"), _spec("backup", "23:40")],
        {"scan": lambda _c: "ok", "backup": lambda _c: "ok"},
        lock,
        Conditions(away=True),
    )
    scheduler.tick(T0 + timedelta(minutes=30))
    scheduler.tick(T0 + timedelta(minutes=40))
    scheduler.wait_idle()
    scheduler.tick(T0 + timedelta(minutes=41))
    assert _outcomes(scheduler, "scan") == [("skipped", "away mode")]
    assert [o for o, _ in _outcomes(scheduler, "backup")] == ["ok"]


def test_a_paused_class_holds_the_job_and_the_backup_runs_after_its_deferral(
    lock: MaintenanceLock,
) -> None:
    """At thermal serious the backup waits, then runs after 6 hours anyway (8.11.4)."""
    serious = Conditions(paused_classes={"background": "thermal_serious"})
    backup = _spec("backup", "00:00", defer_limit_minutes=360)
    scheduler = _scheduler([backup], {"backup": lambda _c: "ok"}, lock, serious)
    midnight = T0 + timedelta(hours=1)
    scheduler.tick(midnight)
    scheduler.tick(midnight + timedelta(hours=5))
    assert scheduler.store.runs("backup") == []
    scheduler.tick(midnight + timedelta(hours=6))
    scheduler.wait_idle()
    scheduler.tick(midnight + timedelta(hours=6, minutes=1))
    (outcome, detail), *_ = _outcomes(scheduler, "backup")
    assert outcome == "ok"
    assert "after 360 min held by thermal_serious" in detail


def test_a_held_job_without_a_deferral_skips_at_its_next_run(lock: MaintenanceLock) -> None:
    """Held all day by a degraded mode, a daily job's run is skipped and logged once."""
    held = Conditions(paused_classes={"maintenance": "no_owner_session"})
    scheduler = _scheduler(
        [_spec("scan", "23:30", job_class="maintenance")], {"scan": lambda _c: "ok"}, lock, held
    )
    scheduler.tick(T0 + timedelta(minutes=30))
    scheduler.tick(T0 + timedelta(days=1, minutes=30))
    assert _outcomes(scheduler, "scan") == [("skipped", "held by no owner session")]


def test_owner_controls_pause_move_and_run_now(lock: MaintenanceLock) -> None:
    """Pause skips runs; moving keeps days and refuses a clash; run now refuses unbuilt jobs."""
    scheduler = _scheduler(
        [_spec("a", "23:30"), _spec("b", "23:40"), _spec("later", "05:00")],
        {"a": lambda _c: "ok", "b": lambda _c: "ok"},
        lock,
    )
    scheduler.set_paused("a", True)
    scheduler.tick(T0 + timedelta(minutes=30))
    assert _outcomes(scheduler, "a") == [("skipped", "paused")]
    with pytest.raises(JobRefusedError, match="already starts at 23:30"):
        scheduler.set_time("b", "23:30", T0)
    scheduler.set_time("b", "23:50", T0)
    assert scheduler.store.moved_to("b") == "23:50"
    assert scheduler.next_due["b"] == T0 + timedelta(minutes=50)
    with pytest.raises(JobRefusedError, match="isn't built"):
        scheduler.run_now("later", T0)
    scheduler.run_now("b", T0)
    scheduler.wait_idle()
    scheduler.tick(T0 + timedelta(minutes=1))
    assert _outcomes(scheduler, "b")[0][1].endswith("run now by the Owner")


def test_a_failing_job_is_recorded_failed_and_the_lock_is_released(lock: MaintenanceLock) -> None:
    """A runner that raises leaves a failed row with its message and frees the lock."""

    def broken(_context: RunContext) -> str:
        msg = "restic exited 3"
        raise RuntimeError(msg)

    scheduler = _scheduler([_spec("backup", "23:30")], {"backup": broken}, lock)
    scheduler.tick(T0 + timedelta(minutes=30))
    scheduler.wait_idle()
    scheduler.tick(T0 + timedelta(minutes=31))
    (outcome, detail), *_ = _outcomes(scheduler, "backup")
    assert outcome == "failed"
    assert detail.startswith("restic exited 3")
    assert lock.held_by() is None


def test_the_lock_is_seen_across_processes(tmp_path: Path) -> None:
    """A second holder of the same file is refused and sees who holds it."""
    one = MaintenanceLock(tmp_path / "m.lock")
    two = MaintenanceLock(tmp_path / "m.lock")
    assert one.acquire("backup-check")
    assert not two.acquire("pruning")
    assert two.held_by() == "backup-check"
    one.release()
    assert two.acquire("pruning")
    two.release()
