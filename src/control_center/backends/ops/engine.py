"""The Schedule page and the backup controls on the scheduler daemon (Phase 8).

Every other engine call keeps its earlier source; only the jobs, prune plans, the restore drill
and the Personal page's daily briefs (20.13, written by the 06:15 job) go to the operations
daemon.
"""

from datetime import UTC, date, datetime
from typing import Any

from aiplatform.operations.schedule import TZ
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.mock.engine import MockPipelineEngine
from control_center.backends.mock.world import MockWorld
from control_center.backends.ops import finance
from control_center.backends.ops.client import OpsClient, OpsUnavailableError
from control_center.contract.common import Principal, StatusLabel
from control_center.contract.personal import FinanceOverview, PersonalOverview
from control_center.contract.recap import FinanceRecap, FinanceRecaps
from control_center.contract.records import (
    Brief,
    FigureSources,
    FinanceClose,
    FinanceCloses,
    StatementImported,
    StatementImportRequest,
)
from control_center.contract.status import Job, ScheduleOverview

NOT_BUILT = StatusLabel(status="neutral", label="Not built yet")
IMPORT_WAIT = 75.0
"""Seconds Brain waits for an import: the daemon gives its child 60."""
LIVE_EMPTY = ("cases", "obligations", "domains", "rules", "sync", "checklist", "recent_changes")
"""Personal sections with no real backend yet; the installed Brain shows them empty."""


def _local(stamp: str | None, now: datetime) -> str:
    """A run time as the Schedule page shows it: HH:MM today or tomorrow, else the day."""
    if not stamp:
        return "—"
    when = datetime.fromisoformat(stamp).astimezone(TZ)
    if (when - now).total_seconds() < 86400:
        return when.strftime("%H:%M")
    return when.strftime("%a %b %-d")


def _last(job: dict[str, Any]) -> StatusLabel:
    if not job.get("built"):
        return NOT_BUILT
    if job.get("running"):
        return StatusLabel(status="in_progress", label="running")
    last = job.get("last")
    if not isinstance(last, dict):
        return StatusLabel(status="neutral", label="not run yet")
    outcome, detail = str(last.get("outcome")), str(last.get("detail", ""))
    status = {"ok": "healthy", "failed": "problem", "skipped": "attention"}.get(outcome, "neutral")
    label = f"{outcome}: {detail}" if outcome != "ok" else f"ok · {detail}"
    return StatusLabel(status=status, label=label.rstrip(" ·:"))  # type: ignore[arg-type]


def _brief(data: dict[str, Any]) -> Brief:
    """A filed daily brief or weekly review as the Personal page lists it."""
    day = str(data.get("date", ""))
    weekly = data.get("kind") == "weekly"
    name, at, kind = (
        ("Weekly review", "18:00", "weekly") if weekly else ("Daily brief", "06:15", "daily")
    )
    try:
        title = f"{name} · {date.fromisoformat(day).strftime('%a %b %-d')} {at}"
    except ValueError:
        title = name
    return Brief(
        id=str(data.get("id", f"{kind}-{day}")),
        kind=kind,  # type: ignore[arg-type]
        title=title,
        summary=str(data.get("summary", "")),
        items=[str(item) for item in data.get("items") or []],
    )


class OpsEngine(MockPipelineEngine):
    """The engine with jobs, prune plans and drills on the scheduler daemon."""

    def __init__(self, world: MockWorld, client: OpsClient) -> None:
        """Read and change jobs through `client`."""
        super().__init__(world)
        self._client = client

    def _overview(self, data: Any) -> ScheduleOverview:
        now = datetime.now(UTC)
        jobs = [
            Job(
                id=str(j["id"]),
                name=str(j["name"]),
                when=str(j["when"]),
                next_run=_local(j.get("next_run"), now) if j.get("built") else "—",
                last_run=_last(j),
                heavy=bool(j.get("heavy")),
                paused=bool(j.get("paused")),
                time=j.get("time"),
            )
            for j in data.get("jobs", [])
        ]
        holder = data.get("lock")
        lock = (
            StatusLabel(status="healthy", label="Free")
            if holder is None
            else StatusLabel(status="in_progress", label=f"Held by {holder}")
        )
        return ScheduleOverview(
            now=now.astimezone(TZ).strftime("%H:%M"),
            lock=lock,
            quiet_hours=str(data.get("quiet_hours", "")),
            jobs=jobs,
        )

    def schedule(self) -> ScheduleOverview:
        """Every job with its rule, next run and last outcome, from the scheduler."""
        return self._overview(self._client.call("schedule.overview"))

    def set_job_paused(self, job_id: str, paused: bool) -> ScheduleOverview:
        """Pause or resume a job at the scheduler."""
        data = self._client.call("schedule.pause", job=job_id, paused=paused)
        self._world.bus.changed("schedule")
        return self._overview(data)

    def run_job(self, job_id: str) -> ScheduleOverview:
        """Run a job now, if nothing holds it."""
        data = self._client.call("schedule.run", job=job_id)
        self._world.bus.changed("schedule", "backups")
        return self._overview(data)

    def set_job_time(self, job_id: str, time: str) -> ScheduleOverview:
        """Move a job, keeping its days; a heavy clash is refused with the reason."""
        data = self._client.call("schedule.time", job=job_id, at=time)
        self._world.bus.changed("schedule")
        return self._overview(data)

    def personal(self) -> PersonalOverview:
        """The Personal page, with the briefs the 06:15 job filed (none if the daemon is down).

        On the installed Brain only the briefs are real yet, so every other section is empty
        rather than filled from fixtures (decision 222).

        Returns:
            The overview, with its briefs from the scheduler.
        """
        overview = super().personal()
        try:
            found = self._client.call("briefs.recent")
        except OpsUnavailableError:
            found = []
        rows = found if isinstance(found, list) else []
        update: dict[str, Any] = {"briefs": [_brief(b) for b in rows if isinstance(b, dict)]}
        if self._world.live:
            update |= {key: [] for key in LIVE_EMPTY}
        return overview.model_copy(update=update)

    def finance(self, principal: Principal, step_up: str | None = None) -> FinanceOverview:
        """The Finance page, computed by the scheduler daemon from the restricted store.

        The passkey proof goes to the daemon unchanged: the daemon has the gate spend it, so
        Brain never decides on its own that Finance is unlocked (decision 252).

        Args:
            principal: Whose finances.
            step_up: The Owner's passkey proof, when the page asked for one.

        Returns:
            The page in whole dollars; empty before the first statement import.
        """
        found = self._client.call("finance.overview", principal=principal, proof=step_up)
        view = found.get("view") if isinstance(found, dict) else None
        return finance.overview(principal, view, datetime.now(UTC).astimezone(TZ).date())

    def import_statement(
        self, principal: Principal, body: StatementImportRequest, step_up: str | None = None
    ) -> StatementImported:
        """Import a statement through the scheduler daemon, which spends the proof (255).

        Brain never opens the restricted store: the daemon has the gate spend the passkey proof,
        then imports as the store's owner and answers with counts.

        Args:
            principal: Whose account.
            body: The file and the account (a page row id) or a new account.
            step_up: The Owner's passkey proof.

        Returns:
            The counts and the toast's words.

        Raises:
            ConflictError: Neither or both account fields, or an account row id not from
                this page.
        """
        if (body.account is None) == (body.new_account is None):
            raise ConflictError("Pick one account, or add a new one.")
        account_id = None
        if body.account is not None:
            if not body.account.startswith("IM-"):
                raise ConflictError("That account isn't on this page.")
            account_id = body.account.removeprefix("IM-")
        found = self._client.call(
            "finance.import",
            wait=IMPORT_WAIT,
            principal=principal,
            filename=body.filename,
            content_base64=body.content_base64,
            account_id=account_id,
            new_account=None if body.new_account is None else body.new_account.model_dump(),
            proof=step_up,
        )
        counts = found if isinstance(found, dict) else {}
        added = int(counts.get("rows_added", 0))
        again = int(counts.get("rows_duplicate", 0))
        rows = "row" if added == 1 else "rows"
        message = f"Imported {added} new {rows}" + (f", {again} already there." if again else ".")
        return StatementImported(
            rows_read=int(counts.get("rows_read", 0)),
            rows_added=added,
            rows_duplicate=again,
            message=message,
        )

    def figure_sources(
        self, principal: Principal, figure_id: str, step_up: str | None = None
    ) -> FigureSources:
        """The rows behind one Finance figure, from the scheduler daemon.

        Args:
            principal: Whose finances.
            figure_id: The figure.
            step_up: The Owner's passkey proof, when the page asked for one.

        Returns:
            The figure and its rows.

        Raises:
            NotFoundError: No figure has that id.
        """
        found = self._client.call(
            "finance.sources", principal=principal, figure_id=figure_id, proof=step_up
        )
        rows = found.get("figure") if isinstance(found, dict) else None
        if not isinstance(rows, dict):
            raise NotFoundError("That figure has no sources here.")
        return finance.figure(rows)

    def finance_closes(self, principal: Principal, step_up: str | None = None) -> FinanceCloses:
        """The months with a filed close, from the scheduler daemon.

        Args:
            principal: Whose finances.
            step_up: The Owner's passkey proof, when the page asked for one.

        Returns:
            The months, newest first.
        """
        found = self._client.call("finance.closes", principal=principal, proof=step_up)
        months = found.get("months") if isinstance(found, dict) else None
        listed = months if isinstance(months, list) else []
        return FinanceCloses(months=[month for month in listed if isinstance(month, str)])

    def finance_close(
        self, principal: Principal, month: str, step_up: str | None = None
    ) -> FinanceClose:
        """One filed close, from the scheduler daemon.

        Args:
            principal: Whose finances.
            month: ``YYYY-MM``; the daemon checks it.
            step_up: The Owner's passkey proof, when the page asked for one.

        Returns:
            The close as the Markdown it was filed as.

        Raises:
            NotFoundError: Nothing is filed for that month.
        """
        found = self._client.call("finance.close", principal=principal, month=month, proof=step_up)
        text = found.get("text") if isinstance(found, dict) else None
        if not isinstance(text, str):
            raise NotFoundError("No close is filed for that month.")
        return FinanceClose(month=month, text=text)

    def finance_recaps(self, principal: Principal, step_up: str | None = None) -> FinanceRecaps:
        """The months with a recap, from the scheduler daemon.

        Args:
            principal: Whose finances.
            step_up: The Owner's passkey proof, when the page asked for one.

        Returns:
            The covers, newest first.
        """
        found = self._client.call("finance.recaps", principal=principal, proof=step_up)
        return finance.recap_answer(FinanceRecaps, found)

    def finance_recap(
        self, principal: Principal, month: str, step_up: str | None = None
    ) -> FinanceRecap:
        """One month's recap, from the scheduler daemon.

        Args:
            principal: Whose finances.
            month: ``YYYY-MM``; the daemon checks it.
            step_up: The Owner's passkey proof, when the page asked for one.

        Returns:
            The month's figures.

        Raises:
            NotFoundError: That month has no recap.
        """
        found = self._client.call("finance.recap", principal=principal, month=month, proof=step_up)
        recap = found.get("recap") if isinstance(found, dict) else None
        if recap is None:
            raise NotFoundError("That month has no recap.")
        return finance.recap_answer(FinanceRecap, recap)

    def run_restore_drill(self) -> None:
        """Start the restore drill now (13.5)."""
        self._client.call("schedule.run", job="restore-drill")
        self._world.bus.changed("backups", "schedule")

    def make_prune_plan(self) -> None:
        """Ask the scheduler what the retention rules would remove now. Removes nothing."""
        self._client.call("prune.plan")
        self._world.bus.changed("backups")

    def discard_prune_plan(self) -> None:
        """Put the plan away."""
        self._client.call("prune.discard")
        self._world.bus.changed("backups")

    def set_pool_mode(self, mode: Any) -> None:
        """Not from here yet: the pool is the engine's (R-28).

        Args:
            mode: The mode asked for.

        Raises:
            ConflictError: Always, with where it will come from.
        """
        raise ConflictError("Pool modes are switched once the real engine is installed (R-28).")

    def pressure_drill(self) -> None:
        """Drills run at the desk, as root, so a page can't fake a degraded mode.

        Raises:
            ConflictError: Always, with the desk command.
        """
        raise ConflictError(
            "Run drills at the desk: sudo /opt/aiplatform/venv/bin/python -m "
            "aiplatform.operations drill memory_warning on"
        )
