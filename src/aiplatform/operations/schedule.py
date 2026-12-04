"""``schedule.yaml``: the jobs and when they run (spec 12.5, 22.x; decision 223).

The file is JSON, which is valid YAML 1.2, as ``policy.yaml`` is (decision 215). Every time is
America/Los_Angeles. A job runs on a fixed rule:

- ``{"every_minutes": N}``: on each multiple of N minutes;
- ``{"at": "HH:MM", "days": D}``: at that time on the days D names (``daily``, ``mon-fri``,
  ``sat``, ``sun``, ``mon``, ...), optionally only on the Nth such day of the month (``"nth": 1``
  is the first Sunday) or never on it (``"except_nth": 2`` keeps the Saturday cycle off the
  second Saturday, which has its own job);
- ``{"at": "HH:MM", "month_day": 1}``: on that day of each month.

The loader refuses a file that breaks 12.5's rules: a heavy job that starts on a Sunday between
01:00 and 03:00, when daylight saving changes, and two heavy jobs that could start in the same
minute, since they take the maintenance lock one at a time (decision 174).
"""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Los_Angeles")
DEFAULT_PATH = Path("/etc/aiplatform/schedule.yaml")

DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_SETS: dict[str, frozenset[int]] = {
    "daily": frozenset(range(7)),
    "mon-fri": frozenset(range(5)),
    **{name: frozenset({i}) for i, name in enumerate(DAY_NAMES)},
}
SUNDAY = 6
DST_START, DST_END = time(1, 0), time(3, 0)
"""Sunday heavy jobs avoid this window, when daylight-saving changes happen (12.5)."""

JOB_CLASSES = frozenset(
    {
        "background",
        "maintenance",
        "engineering",
        "selector",
        "drill",
        "personal",
        "personal_batch",
        "light",
    }
)
"""What a job is, for pausing (8.11.2, 8.11.4) and away mode (7.5)."""

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
SEARCH_DAYS = 70
"""How far ahead a dated rule looks; covers the rarest rule (Nth weekday) with room."""


class ScheduleError(ValueError):
    """The schedule file breaks a rule; the message says which job and why."""


@dataclass(frozen=True)
class JobSpec:
    """One job from ``schedule.yaml``."""

    id: str
    name: str
    section: str
    heavy: bool
    job_class: str
    at: str | None = None
    days: str = "daily"
    nth: int | None = None
    except_nth: int | None = None
    month_day: int | None = None
    every_minutes: int | None = None
    limit_minutes: int | None = None
    defer_limit_minutes: int | None = None
    """How long a paused job class may hold this job before it runs anyway (8.11.4: a backup
    is deferred up to 6 hours, then runs). None: it waits for its next run instead."""
    needs: tuple[str, ...] = ()
    """Degraded modes (12.3) in which the job waits, such as ``drive_missing``."""

    def describe(self) -> str:
        """The rule as the Schedule page shows it, such as ``First Sun 06:30``."""
        if self.every_minutes is not None:
            return f"Every {self.every_minutes} min"
        if self.month_day is not None:
            return f"{_ordinal(self.month_day)} of the month {self.at}"
        days = {"daily": "Daily", "mon-fri": "Mon–Fri"}.get(self.days, self.days.title())
        if self.nth is not None:
            days = f"{('First', 'Second', 'Third', 'Fourth')[self.nth - 1]} {days}"
        text = f"{days} {self.at}"
        if self.except_nth is not None:
            text += f", not the {_ordinal(self.except_nth)}"
        if self.limit_minutes:
            text += f", {self.limit_minutes} min"
        return text

    def day_set(self) -> frozenset[int]:
        """Weekdays the job may run on (Monday is 0)."""
        if self.month_day is not None or self.every_minutes is not None:
            return frozenset(range(7))
        return DAY_SETS[self.days]


def _ordinal(n: int) -> str:
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _week_of_month(day: date) -> int:
    """1 for the first such weekday of the month, 2 for the second, and so on."""
    return (day.day - 1) // 7 + 1


def runs_on(spec: JobSpec, day: date) -> bool:
    """Whether a dated job runs on the local calendar day ``day``."""
    if spec.month_day is not None:
        return day.day == spec.month_day
    if day.weekday() not in spec.day_set():
        return False
    week = _week_of_month(day)
    if spec.nth is not None and week != spec.nth:
        return False
    return not (spec.except_nth is not None and week == spec.except_nth)


def local_start(day: date, at: str) -> datetime:
    """The instant a job set for ``at`` on ``day`` starts, in UTC.

    A time that does not exist (the hour skipped in spring) runs when the clocks have moved on;
    a time that happens twice (the hour repeated in autumn) runs at its first occurrence, so the
    job runs once.
    """
    hour, minute = (int(part) for part in at.split(":"))
    naive = datetime.combine(day, time(hour, minute))
    # fold=0 takes the offset in force before a change: a skipped time lands that far past the
    # jump (02:30 becomes 03:30), and a repeated time is its first occurrence.
    return naive.replace(tzinfo=TZ, fold=0).astimezone(UTC)


def next_run(spec: JobSpec, after: datetime) -> datetime:
    """The first start strictly after ``after``.

    Args:
        spec: The job.
        after: An aware time.

    Returns:
        The start, in UTC.

    Raises:
        ScheduleError: The rule never matches in the next ten weeks, which the loader prevents.
    """
    if spec.every_minutes is not None:
        step = spec.every_minutes * 60
        seconds = int(after.timestamp()) // step * step + step
        return datetime.fromtimestamp(seconds, UTC)
    assert spec.at is not None
    day = after.astimezone(TZ).date()
    for offset in range(SEARCH_DAYS):
        candidate = day + timedelta(days=offset)
        if runs_on(spec, candidate):
            start = local_start(candidate, spec.at)
            if start > after:
                return start
    msg = f"{spec.id}: no run in the next {SEARCH_DAYS} days"
    raise ScheduleError(msg)


def _check_job(spec: JobSpec) -> None:
    if spec.job_class not in JOB_CLASSES:
        msg = f"{spec.id}: unknown class {spec.job_class!r}"
        raise ScheduleError(msg)
    if spec.every_minutes is not None:
        if spec.every_minutes <= 0 or spec.at is not None:
            msg = f"{spec.id}: every_minutes is a positive count and takes no start time"
            raise ScheduleError(msg)
        return
    if spec.at is None or not HHMM.match(spec.at):
        msg = f"{spec.id}: a start time is HH:MM, such as 23:30"
        raise ScheduleError(msg)
    if spec.days not in DAY_SETS:
        msg = f"{spec.id}: days is one of {', '.join(DAY_SETS)}"
        raise ScheduleError(msg)
    if spec.month_day is not None and not 1 <= spec.month_day <= 28:
        msg = f"{spec.id}: month_day is 1 to 28, so every month has it"
        raise ScheduleError(msg)
    if spec.heavy and SUNDAY in spec.day_set() and _in_dst_window(spec):
        msg = f"{spec.id}: Sunday heavy jobs avoid 01:00–03:00, when daylight saving changes"
        raise ScheduleError(msg)


def _in_dst_window(spec: JobSpec) -> bool:
    assert spec.at is not None
    hour, minute = (int(part) for part in spec.at.split(":"))
    start = time(hour, minute)
    if DST_START <= start < DST_END:
        return True
    if spec.limit_minutes is None:
        return False
    end_minutes = hour * 60 + minute + spec.limit_minutes
    return start < DST_START and end_minutes > DST_START.hour * 60


def heavy_clash(spec: JobSpec, others: Iterable[JobSpec]) -> JobSpec | None:
    """Another heavy job that could start in the same minute as ``spec``, if any (decision 174)."""
    if not spec.heavy or spec.at is None:
        return None
    for other in others:
        if other.id == spec.id or not other.heavy or other.at != spec.at:
            continue
        if _could_share_a_day(spec, other):
            return other
    return None


def _could_share_a_day(one: JobSpec, two: JobSpec) -> bool:
    start = date(2027, 1, 1)
    return any(
        runs_on(one, start + timedelta(days=i)) and runs_on(two, start + timedelta(days=i))
        for i in range(366)
    )


def with_time(spec: JobSpec, at: str) -> JobSpec:
    """The job moved to another start time, keeping its days; checked like a loaded job.

    Args:
        spec: The job.
        at: The new start, HH:MM.

    Returns:
        The moved job.

    Raises:
        ScheduleError: The job runs every few minutes, or the new time breaks a rule.
    """
    if spec.at is None:
        msg = f"{spec.name} runs every few minutes; it has no start time."
        raise ScheduleError(msg)
    moved = replace(spec, at=at)
    _check_job(moved)
    return moved


def parse_schedule(raw: dict[str, object]) -> list[JobSpec]:
    """Build and check the jobs from a loaded file.

    Args:
        raw: The file's object.

    Returns:
        The jobs, in file order.

    Raises:
        ScheduleError: A job is malformed, ids repeat, or two heavy jobs clash.
    """
    entries = raw.get("jobs")
    if not isinstance(entries, list):
        msg = "schedule.yaml needs a jobs list"
        raise ScheduleError(msg)
    specs: list[JobSpec] = []
    for entry in entries:
        if not isinstance(entry, dict):
            msg = "each job is an object"
            raise ScheduleError(msg)
        fields = {k: v for k, v in entry.items() if not k.startswith("_")}
        fields["needs"] = tuple(fields.get("needs", ()))
        try:
            spec = JobSpec(**fields)
        except TypeError as exc:
            msg = f"job {entry.get('id')!r}: {exc}"
            raise ScheduleError(msg) from exc
        _check_job(spec)
        specs.append(spec)
    ids = [s.id for s in specs]
    if len(set(ids)) != len(ids):
        msg = "job ids repeat"
        raise ScheduleError(msg)
    for spec in specs:
        clash = heavy_clash(spec, specs)
        if clash is not None:
            msg = f"{spec.id} and {clash.id} are heavy and both start at {spec.at}"
            raise ScheduleError(msg)
    return specs


def load_schedule(path: Path = DEFAULT_PATH) -> list[JobSpec]:
    """Read and check ``schedule.yaml``.

    Args:
        path: The file; ``/etc/aiplatform/schedule.yaml`` on the Mac.

    Returns:
        The jobs.

    Raises:
        ScheduleError: The file is not a JSON object or breaks a rule.
    """
    try:
        raw = json.loads(path.read_text())
    except ValueError as exc:
        msg = f"{path} is not valid JSON-syntax YAML: {exc}"
        raise ScheduleError(msg) from exc
    if not isinstance(raw, dict):
        msg = f"{path} must hold an object"
        raise ScheduleError(msg)
    return parse_schedule(raw)
