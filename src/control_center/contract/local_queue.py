"""The Local agents page: what the Mac's local coding agents are doing (decision 230's queue).

Read-only. The queue runs as the Owner and exports an allowlisted copy of its state for Brain;
Brain shows it and has no way to start, stop or change a task.
"""

from datetime import datetime
from typing import Literal

from pydantic import Field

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
    data_class: Literal["public", "internal", "restricted", "unknown"] = "public"
    """Only public and internal jobs have timelines in the export (decision 257)."""
    job: Literal["code", "draft", "triage", "summarize"] = "code"
    """The job kind (spec v2 section 9); anything the page does not know reads as code."""
    persona: str | None = None
    """The persona file the job runs as (spec v2 section 6), when the spec names one."""
    held: bool = False
    """For a blocked task: it was put on hold by hand, so it did not fail."""
    waiting: str | None
    """For a pending task, why it cannot start yet; None when it is next in line."""
    depends_on: list[str]
    priority: int
    attempts: int
    max_attempts: int
    minutes: int
    """The agent's time limit for one attempt; a run is cut off 20 minutes after it."""
    branch: str | None
    """The ``local/<id>`` branch waiting for Claude's review."""
    replaced_by: list[str]
    """For a superseded task, the tasks it was split into or rewritten as."""
    note: str
    started: datetime | None
    updated: datetime | None
    worker: int | None = None
    """Which of the queue's workers has a running task, from 1; None when the queue does not say."""
    overdue: bool
    """Running past the queue's own time limit for it: the supervisor may have died."""
    last_attempt: QueueAttempt | None


class QueueEvent(ContractModel):
    """One transition, newest first."""

    time: datetime | None
    task: str
    event: str
    note: str


class QueueHour(ContractModel):
    """How many tasks started, finished (ready for review or merged) and failed in one hour."""

    hour: datetime
    started: int
    finished: int
    failed: int
    ran: int = 0
    """Tries that ended in this hour after some work; one that never started is not counted."""
    minutes: float = 0
    """How long those tries worked, together."""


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
    finished_total: int = 0
    """Every job that passed its checks; ``tasks`` leaves out the oldest of a long queue."""
    events: list[QueueEvent]
    build_tasks: dict[str, str] | None = Field(default=None, exclude=True)
    """Internal evidence for release milestones. Never expose the id map in a response."""
    build_counts: dict[str, int] | None = None
    """Complete five workload totals; only when the report is fresh, valid and has unique IDs."""
    workers: int
    """How many jobs the queue runs at once; two from a queue that does not say."""
    activity: list[QueueHour]
    """The last 24 hours, oldest first; empty from a queue too old to report it."""
    reviews: list[QueueReviewList]
    workers_pinned: bool | None = None
    """True when an explicit worker count is set; unknown on a legacy report."""
    workers_reason: str | None = None
    """A short reason code supplied by the supervisor; no raw text."""
    workers_since: datetime | None = None
    """When the setting was observed to change."""


class QueueRunCommand(ContractModel):
    """One command an agent ran in a step, with its exit status and an excerpt of its result."""

    command: str
    exit: int | None
    excerpt: str | None
    """Head and tail of the output, scrubbed; None for a job whose output is never kept."""


class QueueRunFile(ContractModel):
    """A file the job's branch changed."""

    path: str
    added: int | None
    removed: int | None
    """Lines added and removed; None for a binary file."""


class QueueRunApproval(ContractModel):
    """A gate approval a step asked for, and how it ended."""

    action: str
    outcome: str


class QueueRunStep(ContractModel):
    """One step of a job's timeline (decision 257). Prompts are never recorded."""

    step: int
    time: datetime | None
    final: bool
    """The closing line: how the run ended and the files its branch changed."""
    reason: str
    """What the agent wrote before its commands, scrubbed."""
    commands: list[QueueRunCommand]
    approvals: list[QueueRunApproval]
    exit_status: str | None
    files: list[QueueRunFile]


class QueueRun(ContractModel):
    """One attempt of a job: where it runs, how far it is, and its timeline so far."""

    id: str
    attempt: int
    running: bool
    updated: datetime | None
    started: datetime | None
    step_limit: int | None
    route: Literal["local", "burst"]
    """A local worker, or a burst endpoint (spec v2 §4.3)."""
    model: str | None
    tokens_per_second: float | None = None
    """How fast the newest step was written; None until the runner reports it."""
    steps: list[QueueRunStep]


class QueueDecision(ContractModel):
    """One stated reason from a job's timeline (decision 258): why the agent took a step."""

    id: str
    """The job (queue task id)."""
    attempt: int
    step: int
    time: datetime | None
    reason: str
    """What the agent wrote before its commands, scrubbed by the queue's export."""
    route: Literal["local", "burst"]
    model: str | None


class QueueDecisions(ContractModel):
    """The newest stated reasons across the latest attempt of each recent job, newest first."""

    decisions: list[QueueDecision]
    jobs_read: int
    """How many jobs' timelines were read (at most `MAX_JOBS` most recently changed)."""
