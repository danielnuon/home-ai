"""Brain's queue, requests and plan as the one report Atlas reads (ad3)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from aiplatform.pipeline_engine.build_view import BuildPhase, BuildReport, BuildRequest
from aiplatform.pipeline_engine.tools import LEADS, identity_for
from control_center import wiring
from control_center.backends.build_report import HELD, build_report
from control_center.backends.local_queue_runs import FileJobs
from control_center.backends.mock.local_queue import MockLocalQueue
from control_center.backends.mock.requests import MockRequests
from control_center.backends.outbox import Outbox
from control_center.backends.requests import FileRequests
from control_center.contract.build_progress import BuildProgress
from control_center.contract.local_queue import LocalQueueOverview
from control_center.contract.requests import RequestList

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
PLAN = BuildProgress.model_validate(
    {
        "updated": "2026-01-01",
        "focus": {"phase": "p1", "slice": "s1", "title": "The vault", "note": ""},
        "next": ["Pages", "Jobs"],
        "phases": [
            {"id": "p1", "name": "One", "about": "", "state": "building", "slices_done": 1,
             "slices_total": 2, "note": "half"},
        ],
    }
)  # fmt: skip


class Queue(MockLocalQueue):
    """The made-up queue with one task in each state, listed the wrong way round."""

    def __init__(self, **changes: Any) -> None:
        """Keep what the test wants to be different."""
        super().__init__()
        self.changes = changes
        self.asked = 0

    def overview(self) -> LocalQueueOverview:
        """One task a state, two pending; each waits for something and has a note."""
        self.asked += 1
        real = super().overview()
        states = [
            "done",
            "superseded",
            "pending",
            "cancelled",
            "review",
            "blocked",
            "running",
            "pending",
        ]
        tasks = [
            real.tasks[0].model_copy(
                update={
                    "id": f"{state}-{i}", "title": f"T{i}", "state": state, "waiting": f"w{i}",
                    "note": f"n{i}", "data_class": "internal", "updated": NOW if i else None,
                }
            )
            for i, state in enumerate(states)
        ]  # fmt: skip
        base = {"tasks": tasks, "updated": NOW, "workers": 5, "stale": True, "problem": None}
        return real.model_copy(
            update=base | {"counts": {"done": 90}, "build_counts": None} | self.changes
        )


def report_of(queue: MockLocalQueue) -> BuildReport:
    """The report over the made-up requests and plan."""
    return build_report(queue, MockRequests(), PLAN)


def test_tasks_come_in_the_order_atlas_is_asked_about() -> None:
    """Running, stuck, to check, waiting, then the rest; the queue's order within a state."""
    queue = Queue()
    tasks = report_of(queue).tasks
    assert [(t.id, t.why) for t in tasks] == [
        ("running-6", "n6"), ("blocked-5", "n5"), ("review-4", "n4"), ("pending-2", "w2"),
        ("pending-7", "w7"), ("done-0", "n0"), ("superseded-1", "n1"), ("cancelled-3", "n3"),
    ]  # fmt: skip
    assert (tasks[0].title, tasks[0].state, tasks[0].data_class) == ("T6", "running", "internal")
    assert (tasks[0].updated, tasks[5].updated) == ("just before this report", "")
    assert queue.asked == 1


@pytest.mark.parametrize("state", ["blocked", "review"])
def test_stuck_work_and_work_to_check_come_newest_first(state: str) -> None:
    """Only the first rows are shown, so they should be the ones that just happened."""
    base = Queue().overview().tasks[5].model_copy(update={"state": state})
    rows = [
        base.model_copy(update={"id": name, "updated": time})
        for name, time in (("none", None), ("old", NOW), ("new", NOW + timedelta(hours=1)))
    ]
    assert [t.id for t in report_of(Queue(tasks=rows)).tasks] == ["new", "old", "none"]
    waiting = [row.model_copy(update={"state": "pending"}) for row in rows]
    assert [t.id for t in report_of(Queue(tasks=waiting)).tasks] == ["none", "old", "new"]


@pytest.mark.parametrize(
    ("ago", "words"),
    [
        (timedelta(seconds=59), "just before this report"),
        (timedelta(minutes=1), "1 minute before this report"),
        (timedelta(minutes=2), "2 minutes before this report"),
        (timedelta(minutes=59), "59 minutes before this report"),
        (timedelta(hours=1), "1 hour before this report"),
        (timedelta(hours=23), "23 hours before this report"),
        (timedelta(days=1), "1 day before this report"),
        (timedelta(days=5, hours=3), "5 days before this report"),
        (timedelta(minutes=-9), "just before this report"),
    ],
)
def test_ages_are_worked_out_for_the_model(ago: timedelta, words: str) -> None:
    """It has no clock, and made up "15 minutes ago" from the bare times."""
    task = Queue().overview().tasks[5].model_copy(update={"updated": NOW - ago})
    assert report_of(Queue(tasks=[task])).tasks[0].updated == words


def test_the_queues_own_counts_win_over_the_listed_rows() -> None:
    """The export has room for 600 tasks, so counting its rows says too few."""
    counts = {"pending": 74, "superseded": 1}
    full = {"done": 9, "review": 2, "running": 4, "pending": 100, "blocked": 25}
    report = report_of(Queue(counts=counts, build_counts=full))
    assert report.counts == {"superseded": 1} | full
    assert report_of(Queue(counts=counts, build_counts=None)).counts == counts


def test_a_held_task_says_so_before_its_last_note() -> None:
    """Without it Atlas made up a failure; its note may be from a run that passed."""
    held = Queue().overview().tasks[5].model_copy(update={"held": True, "note": ""})
    assert (
        report_of(Queue(tasks=[held])).tasks[0].why
        == f"{HELD} The queue has no note on why, or on who it waits for."
    )
    noted = held.model_copy(update={"note": "Waits for the desk."})
    assert (
        report_of(Queue(tasks=[noted])).tasks[0].why == f"{HELD} Its last note: Waits for the desk."
    )
    failed = held.model_copy(update={"held": False})
    assert report_of(Queue(tasks=[failed])).tasks[0].why == ""


def test_a_pending_task_that_is_next_has_no_reason() -> None:
    """``waiting`` is None then; the note of an earlier step would mislead."""
    real = Queue().overview()
    task = real.tasks[2].model_copy(update={"waiting": None})
    assert report_of(Queue(tasks=[task])).tasks[0].why == ""


def test_the_rest_of_the_report() -> None:
    """The queue's own numbers and times, the requests in their order, and the plan."""
    report = report_of(Queue())
    assert (report.problem, report.updated, report.stale) == ("", NOW.isoformat(), True)
    assert (report.workers, report.counts) == (5, {"done": 90})
    assert report.requests == tuple(
        BuildRequest(r.id, r.title, r.state, r.note) for r in MockRequests().overview().requests
    )
    assert len(report.requests) == 3
    assert report.phases == (BuildPhase("One", "building", "half"),)
    assert (report.now, report.next_up) == ("The vault (plan of 2026-01-01)", ("Pages", "Jobs"))


def test_requests_that_are_not_available_are_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    """Even if the answer still carries some."""
    rows = MockRequests().overview().requests
    answer = RequestList(available=False, problem="No report.", requests=rows)
    monkeypatch.setattr(MockRequests, "overview", lambda _self: answer)
    assert report_of(Queue()).requests == ()


def test_without_an_export_nothing_is_made_up(tmp_path: Path) -> None:
    """Only the plan, which ships with Brain; and reading leaves no file behind."""
    jobs = FileJobs(tmp_path / "queue.json")
    requests = FileRequests(tmp_path / "work.json", Outbox(tmp_path))
    report = build_report(jobs, requests, PLAN)
    assert report.problem
    assert (report.updated, report.tasks, report.requests, report.counts) == ("", (), (), {})
    assert report.phases
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("live", [False, True])
def test_brain_reads_the_files_on_live_data_and_the_samples_otherwise(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, live: bool
) -> None:
    """The engine gets the same queue that the Jobs page shows, and never a sample on the Mac."""
    seen: list[Any] = []
    real = wiring.build_standin
    monkeypatch.setattr(
        wiring, "build_standin", lambda options: seen.append(real(options)) or seen[-1]
    )
    backends, _world = wiring.build_mock_backends(
        engine="standin", live=live, queue_export=tmp_path / "queue.json"
    )
    parts = seen[0]
    thread_id = parts.store.open_thread("atlas", "test")
    session = parts.store.lead_session(thread_id, "full", "web")
    who = identity_for(LEADS["atlas"], session, parts.store.thread(thread_id))
    result = parts.tools.call(who, "pipeline.status", {})["result"]
    assert ("problem" in result) == live
    assert ("counts" in result) == (not live)
    ids = [r["id"] for r in result.get("needs_owner", [])]
    assert ids == ([] if live else ["idea-mock-a"])
    assert isinstance(backends.local_queue, FileJobs if live else MockLocalQueue)


def test_the_local_engine_gets_the_report_too(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The installed Brain runs this one."""
    seen: list[Any] = []

    def stop(options: Any) -> None:
        seen.append(options)
        raise RuntimeError("far enough")

    monkeypatch.setattr(wiring, "build_local", stop)
    with pytest.raises(RuntimeError, match="far enough"):
        wiring.build_mock_backends(engine="local", engine_dir=tmp_path)
    assert seen[0].data_dir == tmp_path
    assert seen[0].build().now.endswith(")")
