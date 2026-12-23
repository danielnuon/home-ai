"""Composes the Today page from every backend, so the phone makes one request (spec 7.17)."""

from datetime import datetime

from control_center.backends.protocols import Backends
from control_center.config import OWNER_TIME_ZONE
from control_center.contract.gate import CriticalDecision
from control_center.contract.today import SetupProgress, TeamMember, TodayOverview
from control_center.contract.work import LiveTask

NEEDS_YOU_SHOWN = 2
"""Approval cards shown in full on Today; the rest are a count with a link (design: Today)."""

TEAM_SHOWN = 4

UNBUILT_WIDGETS = ["agenda", "team", "health", "systems"]
"""Today's widgets whose sources are still fixtures on the installed Brain (decision 222): the
team (Phase 11 Directory), the agenda (Phase 9 cases), and the health and systems tiles, which are
not yet read from the watchdog. The Live widget reads the job queue's own report (decision 263)."""


def build_today(backends: Backends, now: datetime, *, live: bool = False) -> TodayOverview:
    """Gather Today's sections from the gate, the engine and the status aggregator.

    Args:
        backends: Every backend.
        now: The current time.
        live: The installed Brain (`BRAIN_DATA=live`): only the sections with a real source are
            filled; the rest are left empty and named in `unbuilt`.

    Returns:
        Today's page.
    """
    if live:
        return _live_today(backends, now)
    approvals = [a for a in backends.gate.list_approvals() if a.state == "pending"]
    threads = backends.engine.threads().open
    # A thread that waits on an approval card is already in Needs you, as that card.
    asking = [t for t in threads if t.state == "needs_owner" and t.approval_id is None]
    tasks = backends.engine.live_tasks()
    steps = backends.engine.setup_steps()
    required = [step for step in steps if step.required]
    required_done = sum(1 for step in required if step.state == "done")
    spend = backends.status.spend()
    local = now.astimezone(OWNER_TIME_ZONE)
    return TodayOverview(
        date=local.strftime("%A, %B %-d"),
        greeting=_greeting(local.hour),
        open_decision=_first_open(backends.gate.list_decisions()),
        needs_you=approvals[:NEEDS_YOU_SHOWN],
        needs_you_threads=asking,
        needs_you_count=len(approvals) + len(asking),
        blocked_threads=sum(1 for t in threads if t.state == "blocked"),
        review_ready_threads=sum(1 for t in threads if t.state == "review_ready"),
        agenda=backends.engine.agenda(),
        team=_team(tasks),
        tasks=tasks,
        tiles=backends.status.subsystem_tiles(spend),
        metrics=backends.status.health_metrics(),
        setup=None
        if required_done == len(required)
        else SetupProgress(required_done=required_done, required_total=len(required)),
        spend_label=f"${spend.total_usd:.2f} this month",
        alerts=backends.gate.alerts(),
        unbuilt=[],
    )


def _live_today(backends: Backends, now: datetime) -> TodayOverview:
    """Today on the installed Brain: approvals, threads, decisions and alerts only."""
    approvals = [a for a in backends.gate.list_approvals() if a.state == "pending"]
    threads = backends.engine.threads().open
    asking = [t for t in threads if t.state == "needs_owner" and t.approval_id is None]
    local = now.astimezone(OWNER_TIME_ZONE)
    return TodayOverview(
        date=local.strftime("%A, %B %-d"),
        greeting=_greeting(local.hour),
        open_decision=_first_open(backends.gate.list_decisions()),
        needs_you=approvals[:NEEDS_YOU_SHOWN],
        needs_you_threads=asking,
        needs_you_count=len(approvals) + len(asking),
        blocked_threads=sum(1 for t in threads if t.state == "blocked"),
        review_ready_threads=sum(1 for t in threads if t.state == "review_ready"),
        agenda=[],
        team=[],
        tasks=[],
        tiles=[],
        metrics=[],
        setup=None,
        spend_label="",
        alerts=backends.gate.alerts(),
        unbuilt=UNBUILT_WIDGETS,
    )


def _greeting(hour: int) -> str:
    if hour < 12:
        return "Good morning"
    if hour < 18:
        return "Good afternoon"
    return "Good evening"


def _first_open(decisions: list[CriticalDecision]) -> CriticalDecision | None:
    return next((d for d in decisions if d.open), None)


def _team(tasks: list[LiveTask]) -> list[TeamMember]:
    """One member per task's employee, working ones first, as on "Team, right now"."""
    return [
        TeamMember(
            id=task.employee_id,
            name=task.employee_name,
            department=task.department,
            state=task.state,
            doing=task.doing,
            tokens_per_second=task.tokens_per_second,
        )
        for task in tasks[:TEAM_SHOWN]
    ]
