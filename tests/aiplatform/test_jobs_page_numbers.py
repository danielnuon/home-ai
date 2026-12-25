"""The numbers Brain's Jobs page shows come from tries that ran, and a hold is not a failure."""

import datetime
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from control_center.backends.local_queue import parse_export

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
_SPEC = importlib.util.spec_from_file_location("tq_numbers", LOCAL_CODER / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

AT = datetime.datetime(2026, 1, 9, 12, 30, tzinfo=datetime.UTC)


def hours_with(root: Path, *lines: object) -> dict[str, tuple[int, float]]:
    """The hours that have a try, as (tries, minutes), from these metrics lines."""
    path = root / "metrics.jsonl"
    path.write_text("\n".join(x if isinstance(x, str) else json.dumps(x) for x in lines))
    hours = tq.hourly_activity(root / "events.jsonl", AT)
    tq.add_minutes(path, hours, hidden=["review-1"])
    return {h["hour"][11:16]: (h["ran"], h["minutes"]) for h in hours if h["ran"]}


def entry(**change: Any) -> dict[str, Any]:
    """One metrics line of a try that worked for ten minutes."""
    good = {"time": "2026-01-09T12:05:00+00:00", "id": "a", "result": "failed", "minutes": 10.04}
    return good | change


def test_minutes_of_tries_that_ran(tmp_path: Path) -> None:
    """Every try counts, also a second one of the same job, in the hour it ended."""
    earlier = entry(time="2026-01-09T11:59:59+00:00", result="review", minutes=2)
    found = hours_with(tmp_path, entry(), entry(minutes=30), earlier)
    assert found == {"12:00": (2, 40.0), "11:00": (1, 2.0)}


@pytest.mark.parametrize(
    "line",
    [
        entry(minutes=None),
        entry(minutes=0),
        entry(minutes="ten"),
        entry(result="infra"),
        entry(id="review-1"),
        entry(time="2026-01-08T12:59:00+00:00"),
        entry(time=None),
        {"id": "a"},
        [],
        "{",
    ],
)
def test_lines_that_say_nothing_about_a_try(tmp_path: Path, line: object) -> None:
    """Never started, the queue's own trouble, hidden, too old or broken."""
    assert hours_with(tmp_path, line, entry()) == {"12:00": (1, 10.0)}


def test_no_metrics_file(tmp_path: Path) -> None:
    """Every hour still has both numbers."""
    hours = tq.hourly_activity(tmp_path / "events.jsonl", AT)
    tq.add_minutes(tmp_path / "metrics.jsonl", hours)
    assert [(h["ran"], h["minutes"]) for h in hours] == [(0, 0.0)] * 24


def queue_with(root: Path) -> Any:
    """A queue with one waiting task."""
    queue = tq.Queue(root)
    queue.save(tq.new_task("a", {"id": "a"}, None), "queued")
    return queue


def control(queue: Any, verb: str) -> dict[str, Any]:
    """The task as Brain sees it after this control file."""
    (queue.root / "control" / f"a.{verb}").touch()
    queue.apply_controls()
    task = queue.load("a")
    return tq.export_task(task, {"a": task}, queue, tq.hiding(queue.root, [task]))


def test_a_block_by_hand_is_a_hold_until_the_retry(tmp_path: Path) -> None:
    """A job that is retried and then fails by itself has failed."""
    queue = queue_with(tmp_path)
    shown = control(queue, "block")
    assert (shown["state"], shown["held"]) == ("blocked", True)
    assert control(queue, "retry")["held"] is False
    task = queue.load("a") | {"state": "blocked"}
    assert tq.export_task(task, {"a": task}, queue, tq.hiding(queue.root, [task]))["held"] is False


def test_the_whole_export_reaches_brain(tmp_path: Path) -> None:
    """Holds, minutes and the total arrive."""
    queue = queue_with(tmp_path)
    control(queue, "block")
    now = datetime.datetime.now(datetime.UTC)
    (tmp_path / "metrics.jsonl").write_text(json.dumps(entry(time=now.isoformat())))
    tasks = [queue.load("a")]
    counts = {"blocked": 1, "done": 7, "review": 2}
    view = parse_export(tq.export_view(queue, tasks, {"a": tasks[0]}, counts), now)
    assert view.tasks[0].held is True
    assert (sum(h.ran for h in view.activity), sum(h.minutes for h in view.activity)) == (1, 10.0)
    assert view.finished_total == 9


@pytest.mark.parametrize("counts", [None, [], {}, {"done": "many"}, {"done": -5}])
def test_a_broken_total_is_at_least_what_is_listed(counts: object) -> None:
    """Brain counts its own list then, and an old or odd hour has no minutes."""
    done = {"id": "a", "title": "A", "state": "done", "held": True}
    hour = {"hour": AT.isoformat(), "ran": "x", "minutes": -3}
    data = {"version": 1, "updated": AT.isoformat(), "tasks": [done], "events": [], "reviews": []}
    view = parse_export(data | {"counts": counts, "activity": [hour]}, AT)
    assert view.finished_total == 1
    assert view.tasks[0].held is False
    assert (view.activity[0].ran, view.activity[0].minutes) == (0, 0.0)
