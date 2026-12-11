"""The Local agents page: what the Mac's local coding agents are doing (decision 230's queue).

Read-only. The queue runs as the Owner and exports an allowlisted copy of its state for Brain;
Brain shows it and has no way to start, stop or change a task.
"""

from datetime import datetime
from typing import Literal

from control_center.contract.base import ContractModel

QueueState = Literal["running", "pending", "review", "done", "blocked", "cancelled", "superseded"]


class QueueAttempt(ContractModel):
    """How a task's latest attempt ended."""

    ok: bool
    exit_status: str | None
    """How the agent's run ended, such as Submitted or LimitsExceeded; None if it never ran."""
    steps: int
    minutes: float
    note: str
    time: datetime | None


class QueueTask(ContractModel):
    """One task in the queue."""

    id: str
    title: str
    state: QueueState
    waiting: str | None
    """For a pending task, why it cannot start yet; None when it is next in line."""
    depends_on: list[str]
    priority: int
    attempts: int
    max_attempts: int
    branch: str | None
    """The ``local/<id>`` branch waiting for Claude's review."""
    replaced_by: list[str]
    """For a superseded task, the tasks it was split into or rewritten as."""
    note: str
    started: datetime | None
    updated: datetime | None
    overdue: bool
    """Running past the queue's own time limit for it: the supervisor may have died."""
    last_attempt: QueueAttempt | None


class QueueEvent(ContractModel):
    """One transition, newest first."""

    time: datetime | None
    task: str
    event: str
    note: str


class QueueReviewList(ContractModel):
    """A review list a Claude thread keeps beside the queue (``REVIEW-<name>.md``), as text."""

    name: str
    text: str


class LocalQueueOverview(ContractModel):
    """The queue as of its last export, or why there is none."""

    available: bool
    problem: str | None
    """Why nothing is shown: no export yet, or one Brain refused to read."""
    updated: datetime | None
    stale: bool
    """The queue has not reported for a long time; launchd may not be starting it."""
    counts: dict[str, int]
    tasks: list[QueueTask]
    events: list[QueueEvent]
    reviews: list[QueueReviewList]
