"""The scheduler (spec 12.5, 7.5, 8.11): runs each job when ``schedule.yaml`` says, once.

Each tick, a job whose time has come becomes *waiting*, and a waiting job starts as soon as
nothing holds it:

- **Paused by the Owner**: the run is skipped and logged.
- **Away mode** (7.5): maintenance and engineering jobs are skipped.
- **No overlap**: a job whose previous run is still going is skipped, never started twice.
- **A paused class** (a degraded mode, 12.3, or the resource controls, 8.11): the job waits.
  If its class stays paused until its next run, this run is skipped; a job with a deferral
  limit (the backup, 6 hours) runs anyway once the limit passes, since a missed backup costs
  more than a slower build (8.11.3).
- **The maintenance lock** (heavy jobs): the job waits up to 60 minutes for it, then skips to
  its next run and logs the skip.

A job whose runner is not built yet is listed but never scheduled. Runs happen on worker
threads; a run's outcome and detail go to ``ops.db`` and the audit log.
"""

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from aiplatform.audit_logger.chain import Json
from aiplatform.audit_logger.client import AuditSink
from aiplatform.operations.lock import MaintenanceLock
from aiplatform.operations.schedule import TZ, JobSpec, ScheduleError, heavy_clash, next_run
from aiplatform.operations.schedule import with_time as moved_spec
from aiplatform.operations.store import OpsStore

LOCK_WAIT = timedelta(minutes=60)
AWAY_SKIPS = frozenset({"maintenance", "engineering"})
"""Job classes away mode skips (7.5); backups, monitoring and personal jobs keep running."""


class JobRefusedError(ValueError):
    """The Owner's request cannot be done now; the message says why."""


@dataclass(frozen=True)
class Conditions:
    """What the scheduler reads each tick from settings and the watchdog's status file."""

    away: bool = False
    paused_classes: dict[str, str] = field(default_factory=dict)
    modes: frozenset[str] = frozenset()


@dataclass(frozen=True)
class RunContext:
    """What a runner is told about its run."""

    job: JobSpec
    started: datetime
    deadline: datetime | None


type Runner = Callable[[RunContext], str]
"""Runs a job and returns a one-line outcome; raising marks the run failed."""


@dataclass
class _Waiting:
    due: datetime


@dataclass
class _Running:
    run_id: int
    future: Future[str]
    started: datetime
    holds_lock: bool
    note: str = ""


def _iso(when: datetime) -> str:
    return when.astimezone(UTC).isoformat(timespec="seconds")


class Scheduler:
    """Decides when each job runs and records what happened."""

    def __init__(  # noqa: PLR0913, PLR0917 (each part is swapped in tests)
        self,
        specs: list[JobSpec],
        store: OpsStore,
        runners: dict[str, Runner],
        lock: MaintenanceLock,
        audit: AuditSink,
        conditions: Callable[[], Conditions] = Conditions,
    ) -> None:
        """Schedule ``specs``; the Owner's moved times in ``store`` apply."""
        self.store = store
        self.runners = runners
        self.lock = lock
        self.audit = audit
        self.conditions = conditions
        self.specs = {s.id: self._effective(s) for s in specs}
        self.next_due: dict[str, datetime] = {}
        self.waiting: dict[str, _Waiting] = {}
        self.running: dict[str, _Running] = {}
        self.executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="job")

    def _effective(self, spec: JobSpec) -> JobSpec:
        moved = self.store.moved_to(spec.id)
        if moved is None or spec.at is None:
            return spec
        try:
            return moved_spec(spec, moved)
        except ScheduleError:
            return spec

    def built(self, job_id: str) -> bool:
        """Whether the job has a runner in this release."""
        return job_id in self.runners

    def start(self, now: datetime) -> None:
        """Plan every built job's first run after ``now``. Runs missed while down are not run."""
        for job_id, spec in self.specs.items():
            if self.built(job_id):
                self.next_due[job_id] = next_run(spec, now)

    def tick(self, now: datetime) -> None:
        """Collect finished runs, mark due jobs waiting, and start what can start."""
        self._reap(now)
        conditions = self.conditions()
        for job_id, spec in self.specs.items():
            due = self.next_due.get(job_id)
            if due is None:
                continue
            if job_id not in self.waiting and now >= due:
                self.waiting[job_id] = _Waiting(due)
                self.next_due[job_id] = next_run(spec, now)
            if job_id in self.waiting:
                self._try_start(spec, now, conditions)

    def _try_start(self, spec: JobSpec, now: datetime, conditions: Conditions) -> None:
        waiting = self.waiting[spec.id]
        if self.store.paused(spec.id):
            self._skip(spec, waiting, "paused")
            return
        if conditions.away and spec.job_class in AWAY_SKIPS:
            self._skip(spec, waiting, "away mode")
            return
        if spec.id in self.running:
            self._skip(spec, waiting, "previous run still going")
            return
        held_by = _held_by(spec, conditions)
        if held_by is not None:
            limit = spec.defer_limit_minutes
            if limit is not None and now - waiting.due >= timedelta(minutes=limit):
                self._launch(
                    spec, now, waiting.due, note=f"ran after {limit} min held by {held_by}"
                )
            elif now >= self.next_due[spec.id]:
                self._skip(spec, waiting, f"held by {held_by.replace('_', ' ')}")
            return
        if spec.heavy and not self.lock.acquire(spec.id):
            if now - waiting.due >= LOCK_WAIT:
                holder = self.lock.held_by() or "another job"
                self._skip(spec, waiting, f"maintenance lock held by {holder} for 60 min")
            return
        self._launch(spec, now, waiting.due, holds_lock=spec.heavy)

    def _skip(self, spec: JobSpec, waiting: _Waiting, why: str) -> None:
        del self.waiting[spec.id]
        self.store.add_run(spec.id, _iso(waiting.due), "skipped", detail=why)
        self._audit(spec.id, "skipped", why)

    def _launch(
        self,
        spec: JobSpec,
        now: datetime,
        due: datetime,
        *,
        holds_lock: bool = False,
        note: str = "",
    ) -> None:
        self.waiting.pop(spec.id, None)
        deadline = now + timedelta(minutes=spec.limit_minutes) if spec.limit_minutes else None
        context = RunContext(job=spec, started=now, deadline=deadline)
        run_id = self.store.add_run(
            spec.id, _iso(due), "running", started_at=_iso(now), detail=note
        )
        future = self.executor.submit(self.runners[spec.id], context)
        self.running[spec.id] = _Running(run_id, future, now, holds_lock, note)
        self._audit(spec.id, "started", note)

    def _reap(self, now: datetime) -> None:
        for job_id, run in list(self.running.items()):
            if not run.future.done():
                continue
            del self.running[job_id]
            if run.holds_lock:
                self.lock.release()
            error = run.future.exception()
            outcome, detail = (
                ("failed", str(error) or type(error).__name__)
                if error
                else (
                    "ok",
                    run.future.result(),
                )
            )
            minutes = max(1, round((now - run.started).total_seconds() / 60))
            note = f" · {run.note}" if run.note else ""
            self.store.finish_run(run.run_id, outcome, _iso(now), f"{detail} · {minutes} min{note}")
            self._audit(job_id, outcome, detail)

    def wait_idle(self, timeout: float = 10.0) -> None:
        """Wait for running jobs to finish (tests and shutdown)."""
        for run in list(self.running.values()):
            run.future.exception(timeout=timeout)

    def _audit(self, job_id: str, result: str, detail: str) -> None:
        self.audit.emit(
            {
                "event": "scheduled_job",
                "component": "scheduler",
                "target": job_id,
                "result": result,
                "detail": {"why": detail} if detail else {},
            }
        )

    # The Owner's controls (Schedule page, `/job`) -------------------------------------------

    def _spec(self, job_id: str) -> JobSpec:
        spec = self.specs.get(job_id)
        if spec is None:
            msg = "That job doesn't exist."
            raise JobRefusedError(msg)
        return spec

    def set_paused(self, job_id: str, paused: bool) -> None:
        """Pause or resume a job; a paused job's runs are skipped and logged.

        Args:
            job_id: The job.
            paused: True to pause, False to resume.
        """
        self._spec(job_id)
        self.store.set_paused(job_id, paused)
        self._audit(job_id, "paused" if paused else "resumed", "by the Owner")

    def set_time(self, job_id: str, at: str, now: datetime) -> None:
        """Move a job to another start time, keeping its days (decision 174).

        Args:
            job_id: The job.
            at: The new start, HH:MM.
            now: The current time, to plan its next run.

        Raises:
            JobRefusedError: No such job, it runs every few minutes, the time is not HH:MM, or
                another heavy job already starts then.
        """
        spec = self._spec(job_id)
        try:
            moved = moved_spec(spec, at)
        except ScheduleError as exc:
            raise JobRefusedError(str(exc).split(": ", 1)[-1]) from exc
        clash = heavy_clash(moved, self.specs.values())
        if clash is not None:
            msg = (
                f"{clash.name} already starts at {at}. Heavy jobs take the maintenance lock "
                "one at a time."
            )
            raise JobRefusedError(msg)
        self.specs[job_id] = moved
        self.store.set_time(job_id, at)
        if self.built(job_id):
            self.next_due[job_id] = next_run(moved, now)
        self._audit(job_id, "moved", at)

    def run_now(self, job_id: str, now: datetime) -> None:
        """Start a job at once, outside its schedule.

        Args:
            job_id: The job.
            now: The current time.

        Raises:
            JobRefusedError: No such job, it isn't built yet, it is already running, a degraded
                mode holds its class, or (for a heavy job) the maintenance lock is taken.
        """
        spec = self._spec(job_id)
        if not self.built(job_id):
            msg = f"{spec.name} isn't built yet."
            raise JobRefusedError(msg)
        if job_id in self.running:
            msg = f"{spec.name} is already running."
            raise JobRefusedError(msg)
        held_by = _held_by(spec, self.conditions())
        if held_by is not None:
            msg = f"{spec.name} is held: {held_by.replace('_', ' ')}."
            raise JobRefusedError(msg)
        if spec.heavy and not self.lock.acquire(job_id):
            msg = f"The maintenance lock is held by {self.lock.held_by()}; try when it's free."
            raise JobRefusedError(msg)
        self._launch(spec, now, now, holds_lock=spec.heavy, note="run now by the Owner")

    # What Brain shows ------------------------------------------------------------------------

    def overview(self, now: datetime) -> Json:
        """Every job with its rule, next and last run, for the Schedule page."""
        jobs = []
        for job_id, spec in self.specs.items():
            last = self.store.last_run(job_id)
            due = self.next_due.get(job_id)
            jobs.append(
                {
                    "id": job_id,
                    "name": spec.name,
                    "when": spec.describe(),
                    "time": spec.at,
                    "heavy": spec.heavy,
                    "class": spec.job_class,
                    "built": self.built(job_id),
                    "paused": self.store.paused(job_id),
                    "running": job_id in self.running,
                    "waiting": job_id in self.waiting,
                    "next_run": _iso(due) if due else None,
                    "last": None
                    if last is None
                    else {"outcome": last.outcome, "detail": last.detail, "due_at": last.due_at},
                }
            )
        return {
            "now": _iso(now),
            "time_zone": str(TZ),
            "lock": self.lock.held_by(),
            "jobs": jobs,
        }


def _held_by(spec: JobSpec, conditions: Conditions) -> str | None:
    """The degraded mode or resource control holding this job, if any."""
    if spec.job_class in conditions.paused_classes:
        return conditions.paused_classes[spec.job_class]
    return next((need for need in spec.needs if need in conditions.modes), None)
