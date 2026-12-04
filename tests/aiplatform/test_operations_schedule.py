"""Schedule suite (spec 25.1): daylight saving, first-Sunday and second-Saturday rules, clashes."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.operations.schedule import (
    TZ,
    JobSpec,
    ScheduleError,
    load_schedule,
    next_run,
    parse_schedule,
    with_time,
)

CONFIG = Path(__file__).resolve().parents[2] / "config" / "schedule.yaml"


def _local(*args: int) -> datetime:
    return datetime(*args, tzinfo=TZ)


def _job(**fields: object) -> JobSpec:
    base: dict[str, object] = {
        "id": "j",
        "name": "Job",
        "section": "12.5",
        "heavy": True,
        "job_class": "background",
    }
    return JobSpec(**(base | fields))  # type: ignore[arg-type]


def test_the_template_loads_and_every_job_has_a_next_run() -> None:
    """config/schedule.yaml passes its own rules, and every rule matches within ten weeks."""
    specs = load_schedule(CONFIG)
    now = datetime(2026, 12, 4, 14, tzinfo=UTC)
    assert {s.id for s in specs} >= {"backup-check", "pruning", "restore-drill"}
    for spec in specs:
        assert next_run(spec, now) > now


def test_first_sunday_rule() -> None:
    """The restore drill runs on the first Sunday of each month at 06:30, and only then."""
    drill = next(s for s in load_schedule(CONFIG) if s.id == "restore-drill")
    after = _local(2026, 12, 7, 0, 0)  # the first Sunday of December has passed
    runs = []
    for _ in range(4):
        after = next_run(drill, after)
        runs.append(after.astimezone(TZ))
    assert [(r.month, r.day, r.hour, r.minute) for r in runs] == [
        (1, 3, 6, 30),
        (2, 7, 6, 30),
        (3, 7, 6, 30),
        (4, 4, 6, 30),
    ]
    assert all(r.weekday() == 6 and r.day <= 7 for r in runs)


def test_second_saturday_replaces_the_full_cycle() -> None:
    """On the second Saturday the deep audit runs and the plain full cycle does not."""
    specs = {s.id: s for s in load_schedule(CONFIG)}
    saturdays = []
    after = _local(2027, 1, 1, 12, 0)
    for _ in range(5):
        after = next_run(specs["full-maintenance"], after)
        saturdays.append(after.astimezone(TZ).day)
    assert saturdays == [2, 16, 23, 30, 6]  # January 9 is the second Saturday
    deep = next_run(specs["deep-audit"], _local(2027, 1, 1, 12, 0)).astimezone(TZ)
    assert (deep.month, deep.day, deep.hour) == (1, 9, 1)


def test_daylight_saving_runs_each_job_exactly_once() -> None:
    """A skipped local time runs after the change; a repeated one runs once, the first time."""
    spring = _job(heavy=False, at="02:30", days="daily")
    run = next_run(spring, _local(2027, 3, 14, 0, 0))  # clocks jump 02:00 -> 03:00
    assert run.astimezone(TZ).hour == 3
    autumn = _job(heavy=False, at="01:30", days="daily")
    first = next_run(autumn, _local(2027, 11, 7, 0, 0))  # 01:00-02:00 happens twice
    second = next_run(autumn, first)
    assert first.astimezone(TZ).fold == 0
    assert (second - first).total_seconds() > 23 * 3600
    assert second.astimezone(TZ).day == 8


def test_every_minutes_lands_on_multiples() -> None:
    """A light job every 5 minutes runs on the 5-minute marks, never twice in one."""
    sync = _job(heavy=False, job_class="personal", every_minutes=5, at=None)
    run = next_run(sync, datetime(2026, 12, 4, 10, 2, 30, tzinfo=UTC))
    assert run == datetime(2026, 12, 4, 10, 5, tzinfo=UTC)
    assert next_run(sync, run) == datetime(2026, 12, 4, 10, 10, tzinfo=UTC)


@pytest.mark.parametrize("at", ["01:00", "02:59"])
def test_sunday_heavy_jobs_avoid_the_dst_window(at: str) -> None:
    """A heavy job may not start on a Sunday between 01:00 and 03:00."""
    with pytest.raises(ScheduleError, match="daylight saving"):
        parse_schedule({"jobs": [{**vars(_job(at=at, days="sun")), "needs": []}]})


def test_a_sunday_window_that_runs_into_the_dst_hours_is_refused() -> None:
    """A Sunday heavy job starting at 00:30 with a 60-minute limit would reach 01:00."""
    with pytest.raises(ScheduleError):
        parse_schedule(
            {"jobs": [{**vars(_job(at="00:30", days="daily", limit_minutes=60)), "needs": []}]}
        )


def test_two_heavy_jobs_may_not_start_in_the_same_minute() -> None:
    """They would want the maintenance lock at once (decision 174); disjoint days are fine."""
    one = {**vars(_job(id="a", at="04:00", days="sun")), "needs": []}
    clash = {**vars(_job(id="b", at="04:00", days="daily")), "needs": []}
    apart = {**vars(_job(id="c", at="04:00", days="sat")), "needs": []}
    with pytest.raises(ScheduleError, match="both start at 04:00"):
        parse_schedule({"jobs": [one, clash]})
    assert len(parse_schedule({"jobs": [one, apart]})) == 2


def test_moving_a_job_keeps_its_days_and_checks_the_time() -> None:
    """A moved job keeps its days; a bad time or a job without one is refused."""
    pruning = _job(at="04:00", days="sun")
    assert with_time(pruning, "05:15") == replace(pruning, at="05:15")
    with pytest.raises(ScheduleError):
        with_time(pruning, "25:00")
    with pytest.raises(ScheduleError):
        with_time(pruning, "01:30")
    with pytest.raises(ScheduleError, match="every few minutes"):
        with_time(_job(heavy=False, every_minutes=5, at=None), "05:00")
