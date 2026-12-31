"""The build's state as plain data for Atlas (spec v2 section 19.2).

The engine can't import Brain, so Brain turns what it already shows, the queue's export, the
factory requests and the build plan, into one ``BuildReport`` each time Atlas asks. It only reads.
"""

from datetime import UTC, datetime

from aiplatform.pipeline_engine.build_view import (
    BuildPhase,
    BuildReport,
    BuildRequest,
    BuildTask,
)
from control_center.backends.protocols import LocalQueue, Requests
from control_center.contract.build_progress import BuildProgress
from control_center.contract.local_queue import QueueTask

_FIRST = ("running", "blocked", "review", "pending")
"""The states Atlas is asked about most, in this order; the others follow."""
_NEWEST = ("blocked", "review")
"""Long lists of which Atlas gets only the first rows, so those are what just happened."""
HELD = "On hold by hand."


def _iso(time: datetime | None) -> str:
    """The time as ISO text, or ``""``."""
    return time.isoformat() if time else ""


def _age(time: datetime | None, report: datetime | None) -> str:
    """How long before the report this was, in words; the model has no clock to work it out."""
    if time is None or report is None:
        return ""
    minutes = max(int((report - time).total_seconds() // 60), 0)
    for size, unit in ((1440, "day"), (60, "hour"), (1, "minute")):
        if minutes >= size:
            count = minutes // size
            return f"{count} {unit}{'s' if count > 1 else ''} before this report"
    return "just before this report"


def _rank(task: QueueTask) -> int:
    """Where the task's state comes in the report."""
    return _FIRST.index(task.state) if task.state in _FIRST else len(_FIRST)


def _ordered(tasks: list[QueueTask]) -> list[QueueTask]:
    """By state; stuck work and work to check newest first, the rest in the queue's own order."""
    old = datetime.min.replace(tzinfo=UTC)
    newest = sorted(tasks, key=lambda task: task.updated or old, reverse=True)
    recent = [task for task in newest if task.state in _NEWEST]
    return sorted(recent + [task for task in tasks if task.state not in _NEWEST], key=_rank)


def _task(task: QueueTask, report: datetime | None) -> BuildTask:
    """One task, with why it waits or the note of its last step."""
    why = task.waiting if task.state == "pending" else task.note
    if task.held:
        why = (
            f"{HELD} Its last note: {why}"
            if why
            else f"{HELD} The queue has no note on why, or on who it waits for."
        )
    return BuildTask(
        task.id, task.title, task.state, why or "", task.data_class, _age(task.updated, report)
    )


def build_report(jobs: LocalQueue, requests: Requests, plan: BuildProgress) -> BuildReport:
    """Everything Atlas may know about the build at this moment.

    Args:
        jobs: The queue's export.
        requests: The factory requests.
        plan: The build plan shipped with this release.

    Returns:
        The report. Private titles are still in it; ``build_view`` keeps them out of every answer.
    """
    queue = jobs.overview()
    asked = requests.overview()
    return BuildReport(
        problem=queue.problem or "",
        updated=_iso(queue.updated),
        stale=queue.stale,
        workers=queue.workers,
        counts=dict(queue.counts | (queue.build_counts or {})),
        tasks=tuple(_task(task, queue.updated) for task in _ordered(queue.tasks)),
        requests=tuple(
            BuildRequest(row.id, row.title, row.state, row.note)
            for row in (asked.requests if asked.available else [])
        ),
        phases=tuple(BuildPhase(phase.name, phase.state, phase.note) for phase in plan.phases),
        now=f"{plan.focus.title} (plan of {plan.updated})",
        next_up=tuple(plan.next),
    )
