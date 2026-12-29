"""The Local agents page on the installed Brain: reads the queue's export, nothing else.

The queue (``scripts/local-coder/task_queue.py``) runs as the Owner; Brain runs as aiportal.
The queue writes ``queue.json`` into ``/var/aiplatform/localqueue`` (``owner:aiportal 750``), and
Brain reads only that file. The file is treated as outside input: opened without following a
link, refused unless it is a regular file under the size cap, and every field is checked and
capped again here, so a bad or hostile export shows as a problem, not as page content.
"""

import json
import math
import os
import re
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, cast, get_args

from pydantic import ValidationError

from control_center.backends.build_counts import build_counts
from control_center.contract.local_queue import (
    LocalQueueOverview,
    QueueAttempt,
    QueueEvent,
    QueueHour,
    QueueReviewList,
    QueueState,
    QueueTask,
)

EXPORT_PATH = Path("/var/aiplatform/localqueue/queue.json")
MAX_BYTES = 1_000_000
"""The export is ~100 KB with a hundred tasks; anything far larger is refused unread."""
STALE_AFTER = timedelta(hours=2)
"""launchd starts the queue every 15 minutes and it reports each time, so two hours is silence."""
GRACE = timedelta(minutes=90)
"""Beyond the agent's minutes: the queue's 20-minute kill margin, then the fetch, the re-run
checks (up to 15 minutes each) and the push. Past that the run is overdue."""
FUTURE_SLACK = timedelta(minutes=5)
TEXT_CAP = 300
REVIEW_CAP = 16_000
MAX_TASKS = 1_000
MAX_EVENTS = 40
MAX_REVIEWS = 8
FINISHED = ("review", "done")
DEFAULT_WORKERS = 2
"""What the queue starts with when its export does not say (``task_queue.py --workers``)."""
MAX_WORKERS = 16
"""Far more than the Mac runs; a larger number is a broken report, not a count."""


def empty(problem: str) -> LocalQueueOverview:
    """The page with nothing to show, and why."""
    return LocalQueueOverview(
        available=False,
        problem=problem,
        updated=None,
        stale=False,
        counts={},
        tasks=[],
        events=[],
        workers=DEFAULT_WORKERS,
        activity=[],
        reviews=[],
    )


def read_export(path: Path) -> bytes:
    """The export's bytes; raises OSError or ValueError for a link, a non-file or an oversize file.

    Args:
        path: The export file.

    Returns:
        Its contents.

    Raises:
        ValueError: It is not a regular file, or it is larger than `MAX_BYTES`.
    """
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        info = os.fstat(src.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("not a regular file")
        if info.st_size > MAX_BYTES:
            raise ValueError("too large")
        data = src.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("too large")
    return data


def _text(value: Any, cap: int = TEXT_CAP) -> str:
    return "".join(c for c in str(value or "") if c in "\n\t" or c.isprintable())[:cap]


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _when(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _int(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _finite(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return 0.0
    try:
        number = float(value)
    except OverflowError:
        return 0.0
    return number if math.isfinite(number) else 0.0


def _attempt(last: dict[str, Any]) -> QueueAttempt:
    return QueueAttempt(
        ok=last.get("ok") is True,
        exit_status=_text(last.get("exit_status"), 40) or None,
        steps=_int(last.get("steps")),
        minutes=_finite(last.get("minutes")),
        note=_text(last.get("note")),
        time=_when(last.get("time")),
    )


DataClass = Literal["public", "internal", "restricted", "unknown"]
JobKind = Literal["code", "draft", "triage", "summarize"]
PERSONA_ID = re.compile(r"[a-z][a-z0-9-]{1,63}")


def _data_class(value: Any) -> DataClass:
    if value in ("public", "internal", "restricted"):
        return cast(DataClass, value)
    return "unknown"


def _job(value: Any) -> JobKind:
    if value in get_args(JobKind):
        return cast(JobKind, value)
    return "code"


def _persona(value: Any) -> str | None:
    text = _text(value, 64)
    return text if PERSONA_ID.fullmatch(text) else None


def _worker(value: Any) -> int | None:
    number = _int(value)
    return number if number > 0 else None


def _workers(value: Any, tasks: list[QueueTask]) -> int:
    """Jobs at once, as reported if believable; never fewer than are running now."""
    running = sum(t.state == "running" for t in tasks)
    reported = _worker(value) or DEFAULT_WORKERS
    return max(reported if reported <= MAX_WORKERS else DEFAULT_WORKERS, running)


def _worker_setting(
    data: dict[str, Any], workers: int, now: datetime
) -> tuple[bool | None, str | None, datetime | None]:
    """Only name a setting if it explains the count the page actually displays."""
    # While draining a lower limit, Jobs shows all busy slots, not the new pin.
    if _worker(data.get("workers")) != workers or workers > MAX_WORKERS:
        return None, None, None
    reason = data.get("workers_reason")
    if reason not in ("pinned", "override", "default"):
        return None, None, None
    pinned = reason != "default"
    if data.get("workers_pinned") is not pinned:
        return None, None, None
    since = _when(data.get("workers_since"))
    if since is not None and since > now + FUTURE_SLACK:
        since = None
    return pinned, reason, since


def _task(raw: dict[str, Any], now: datetime) -> QueueTask:
    last = raw.get("last_attempt")
    started = _when(raw.get("started"))
    state = raw.get("state")
    if state not in get_args(QueueState):
        raise ValueError(f"unknown state {state!r}")
    limit = timedelta(minutes=max(_int(raw.get("minutes")), 1)) + GRACE
    return QueueTask(
        id=_text(raw.get("id"), 64),
        title=_text(raw.get("title")),
        state=cast(QueueState, state),
        held=state == "blocked" and raw.get("held") is True,
        data_class=_data_class(raw.get("data_class", "public")),
        job=_job(raw.get("job")),
        persona=_persona(raw.get("persona")),
        waiting=_text(raw.get("waiting")) or None,
        depends_on=[_text(d, 64) for d in _list(raw.get("depends_on"))][:20],
        priority=_int(raw.get("priority")),
        attempts=_int(raw.get("attempts")),
        max_attempts=_int(raw.get("max_attempts")),
        minutes=_int(raw.get("minutes")),
        branch=_text(raw.get("branch"), 80) or None,
        replaced_by=[_text(r, 64) for r in _list(raw.get("replaced_by"))][:20],
        note=_text(raw.get("note")),
        started=started,
        updated=_when(raw.get("updated")),
        worker=_worker(raw.get("worker")) if state == "running" else None,
        overdue=state == "running" and started is not None and now - started > limit,
        last_attempt=_attempt(last) if isinstance(last, dict) else None,
    )


def _tasks(raw: list[Any], now: datetime) -> list[QueueTask]:
    """Every task that checks out; one odd task (a state from a newer queue) is left out alone."""
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            out.append(_task(item, now))
        except (ValidationError, ValueError, TypeError, OverflowError):
            continue
    return out


def _activity(raw: list[Any]) -> list[QueueHour]:
    """Up to 24 hourly buckets that have a time; counts that are not whole numbers read as 0."""
    out: dict[datetime, QueueHour] = {}
    for item in raw[-24:]:
        hour = _when(item.get("hour")) if isinstance(item, dict) else None
        if hour is not None:
            counts = {
                k: max(_int(item.get(k)), 0) for k in ("started", "finished", "failed", "ran")
            }
            minutes = max(_finite(item.get("minutes")), 0.0)
            out[hour] = QueueHour(hour=hour, minutes=minutes, **counts)  # one bucket per hour
    return list(out.values())


def _stale(updated: datetime | None, tasks: list[QueueTask], now: datetime) -> bool:
    """Silent too long. The queue writes only on transitions, so a long run is allowed for."""
    if updated is None or updated > now + FUTURE_SLACK:
        return True
    # An undated, future or inconsistent start cannot extend the lifetime of the report.
    if any(
        t.state == "running"
        and t.started is not None
        and t.started <= now
        and t.started - updated <= FUTURE_SLACK
        and not t.overdue
        for t in tasks
    ):
        return False
    return now - updated > STALE_AFTER


def _confirmed_target(raw: dict[str, Any], key: str, state: str) -> bool:
    """A matching visible row must agree before any lossy display formatting."""
    return (
        raw.get("id") == key
        and raw.get("state") == state
        and raw.get("data_class", "public") == "public"
        and raw.get("job", "code") == "code"
        and raw.get("was_private", False) is False
        and raw.get("work_step", False) is False
    )


def _build_tasks(
    data: dict[str, Any],
    totals: dict[str, int] | None,
    counts: dict[str, int],
    shown: list[QueueTask],
) -> dict[str, str] | None:
    """Admit bounded evidence only when consistent with the same fresh, complete report."""
    if totals is None or type(data.get("version")) is not int or data["version"] != 1:
        return None
    raw = data.get("build_tasks")
    if not isinstance(raw, dict) or not 0 < len(raw) <= 512:
        return None
    # Totals are available only after validating all rows and checking identifier uniqueness.
    visible = {task.id: row for task, row in zip(shown, data["tasks"], strict=True)}
    spare = {state: total - counts.get(state, 0) for state, total in totals.items()}
    result: dict[str, str] = {}
    for key, state in raw.items():
        if (
            not isinstance(key, str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", key)
            or not isinstance(state, str)
            or state not in spare
        ):
            return None
        if key in visible:
            if not _confirmed_target(visible[key], key, state):
                return None
        else:
            # Each off-screen id consumes a distinct slot in the correct state.
            if spare[state] <= 0:
                return None
            spare[state] -= 1
        result[key] = state
    return result


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguous repeated fields before a JSON decoder silently picks the last one."""
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("repeated JSON field")
    return values


def _next_check(
    stale: bool,
    updated: datetime | None,
    tasks: list[QueueTask],
    now: datetime,
) -> datetime | None:
    """Compute the next time to check the export again.

    Returns None when the report is missing an update.
    Schedules updated - FUTURE_SLACK when the timestamp is too far ahead,
    enabling recovery of stale future reports.
    Returns None when the report is stale after the future check.
    Schedules now + 1 minute for running jobs.
    Otherwise schedules updated + STALE_AFTER.
    """
    if updated is None:
        return None
    diff = updated - now
    if diff > FUTURE_SLACK:
        return now + (diff - FUTURE_SLACK)
    if stale:
        return None
    if any(t.state == "running" and not t.overdue for t in tasks):
        return now + timedelta(minutes=1)
    return updated + STALE_AFTER


def parse_export(data: Any, now: datetime) -> LocalQueueOverview:
    """The page from a decoded export; raises ValueError or ValidationError on a bad shape.

    Args:
        data: The decoded JSON.
        now: The current time, for staleness and overdue runs.

    Returns:
        The overview.

    Raises:
        ValueError: The export is not a version 1 object or its lists are not lists.
    """
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("not a version 1 export")
    tasks, events, reviews = data.get("tasks"), data.get("events"), data.get("reviews")
    if not (isinstance(tasks, list) and isinstance(events, list) and isinstance(reviews, list)):
        raise ValueError("tasks, events and reviews must be lists")
    updated = _when(data.get("updated"))
    shown = _tasks(tasks[:MAX_TASKS], now)
    counts: dict[str, int] = {}
    for task in shown:  # from the tasks shown, not the export's own counts
        counts[task.state] = counts.get(task.state, 0) + 1
    own = data.get("counts")
    reported = [_int(own.get(state)) for state in FINISHED] if isinstance(own, dict) else []
    workers = _workers(data.get("workers"), shown)
    pinned, reason, since = _worker_setting(data, workers, now)
    # Check for unique IDs and no dropped rows
    unique_ids = {t.id for t in shown}
    no_dropped = len(shown) == len(tasks)
    is_stale = _stale(updated, shown, now)
    build_counts_result = None
    if updated is not None and not is_stale and no_dropped and len(unique_ids) == len(shown):
        build_counts_result = build_counts(own, counts)
    return LocalQueueOverview(
        available=True,
        problem=None,
        updated=updated,
        stale=is_stale,
        counts=counts,
        tasks=shown,
        finished_total=max(sum(reported), sum(counts.get(state, 0) for state in FINISHED)),
        build_counts=build_counts_result,
        build_tasks=_build_tasks(data, build_counts_result, counts, shown),
        events=[
            QueueEvent(
                time=_when(e.get("time")),
                task=_text(e.get("id"), 64),
                event=_text(e.get("event"), 32),
                note=_text(e.get("note")),
            )
            for e in events[:MAX_EVENTS]
            if isinstance(e, dict)
        ],
        workers=workers,
        workers_pinned=pinned,
        workers_reason=reason,
        workers_since=since,
        activity=_activity(_list(data.get("activity"))),
        reviews=[
            QueueReviewList(name=_text(r.get("name"), 64), text=_text(r.get("text"), REVIEW_CAP))
            for r in reviews[:MAX_REVIEWS]
            if isinstance(r, dict)
        ],
    )


class FileLocalQueue:
    """The queue's export file, read on every request (it is small and changes often)."""

    def __init__(self, path: Path = EXPORT_PATH) -> None:
        """Read the export at `path`."""
        self._path = path
        self._cache: tuple[str, bool, datetime | None] | None = None

    def overview(self) -> LocalQueueOverview:
        """The queue as of its last export, or an empty page that says why."""
        try:
            data = read_export(self._path)
        except FileNotFoundError:
            return empty(
                "The queue has not reported yet. It writes here the next time it starts, once "
                "this Brain's installer has made its folder."
            )
        except (OSError, ValueError):
            return empty("The queue's report could not be read: it is not a plain, small file.")
        try:
            report = json.loads(data, object_pairs_hook=_unique_object)
            return parse_export(report, datetime.now(UTC))
        except (ValueError, ValidationError, RecursionError):  # JSONDecodeError is a ValueError
            return empty("The queue's report is not in a shape Brain understands.")

    def fingerprint(self) -> str:
        """Changes when the export does; Brain polls it to publish `changed: local-queue`."""
        try:
            info = self._path.lstat()
        except OSError:
            self._cache = None
            return ""
        marker = f"{info.st_mtime_ns}:{info.st_size}:{info.st_ino}"
        now = datetime.now(UTC)
        if self._cache is None or self._cache[0] != marker:
            overview = self.overview()
            stale = overview.stale
            updated = overview.updated
            next_check = _next_check(stale, updated, overview.tasks, now)
            self._cache = (marker, stale, next_check)
        else:
            marker, stale, next_check = self._cache
            if next_check is not None and now >= next_check:
                overview = self.overview()
                stale = overview.stale
                updated = overview.updated
                next_check = _next_check(stale, updated, overview.tasks, now)
                self._cache = (marker, stale, next_check)
        return f"{int(stale)}:{marker}"
