"""The queue takes the jobs the Owner starts in Brain on every pass (jb3)."""

import json
import sys
from pathlib import Path

import pytest

from tests.aiplatform.test_jb1_read_job import GOOD
from tests.aiplatform.test_ob5_queue_collects import MARKER, said, tq

NEW = "job-20260102-030405-a1b2c3"


@pytest.fixture
def q(tmp_path: Path) -> tq.Queue:
    """A queue with an empty job outbox."""
    (tmp_path / "jobs").mkdir()
    return tq.Queue(tmp_path / "q", job_outbox_dir=tmp_path / "jobs")


def _leave(folder: Path, job_id: str = NEW) -> Path:
    """Leave one job as Brain does."""
    path = folder / f"{job_id}.json"
    path.write_text(json.dumps(GOOD))
    return path


def _tasks(q: tq.Queue, ids: list[str], state: str) -> None:
    """Known tasks in one state."""
    for task_id in ids:
        q.save(tq.new_task(task_id, {}, None) | {"state": state}, "queued")


def _brain_ids(count: int) -> list[str]:
    return [f"job-20260101-000000-{number:06x}" for number in range(count)]


def test_a_job_becomes_a_waiting_task(q: tq.Queue) -> None:
    """With the class, persona and priority the queue sets."""
    path = _leave(q.job_outbox_dir)
    tq._collect_jobs(q)
    q.ingest()
    task = q.load(NEW)
    shown = {key: task[key] for key in ("state", "job", "data_class", "priority", "persona")}
    assert shown == {
        "state": "pending",
        "job": "summarize",
        "data_class": "internal",
        "priority": 2,
        "persona": "po-1-atlas",
    }
    assert not path.exists()
    assert said(q) == [f"{NEW}: took a summarize job"]


def test_jobs_are_taken_before_the_inbox_is_read(
    q: tq.Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Decisions, jobs, then the inbox, once per pass."""
    order: list[str] = []
    monkeypatch.setattr(tq, "_collect_decisions", lambda _q: order.append("decisions"))
    monkeypatch.setattr(tq, "_collect_jobs", lambda _q: order.append("jobs"))
    monkeypatch.setattr(q, "ingest", lambda: order.append("inbox"))
    tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)
    assert order == ["decisions", "jobs", "inbox"]


def test_without_a_job_outbox_nothing_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A queue in a test never touches the real folder."""
    monkeypatch.setattr(tq.job_requests, "collect_jobs", lambda *_: pytest.fail("read"))
    tq._collect_jobs(tq.Queue(tmp_path / "q"))


@pytest.mark.parametrize("state", ["pending", "running"])
def test_twenty_of_brains_jobs_hold_back_the_next(q: tq.Queue, state: str) -> None:
    """The new one stays in the outbox, without a line."""
    path = _leave(q.job_outbox_dir)
    _tasks(q, _brain_ids(20), state)
    tq._collect_jobs(q)
    assert path.exists()
    assert said(q) == []


def test_finished_and_ordinary_tasks_do_not_count(q: tq.Queue) -> None:
    """Only Brain's own jobs that still wait or run do, and nineteen leave room for one."""
    path = _leave(q.job_outbox_dir)
    _tasks(q, _brain_ids(20), "done")
    _tasks(q, [f"job-{number}" for number in range(20)], "pending")
    _tasks(q, _brain_ids(19), "pending")
    tq._collect_jobs(q)
    assert not path.exists()


@pytest.mark.parametrize("error", [PermissionError(MARKER), ValueError(MARKER)])
def test_a_folder_that_cannot_be_read(
    q: tq.Queue, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """The queue goes on, and the log says so once and without the error's text."""

    def broken(*_args: object) -> list[str]:
        raise error

    monkeypatch.setattr(tq.job_requests, "collect_jobs", broken)
    (q.root / "inbox" / "x.md").write_text("---\nid: plain\n---\n# Plain\n")
    tq._collect_jobs(q)
    tq._collect_jobs(q)
    assert q.ingest() == ["plain"]
    assert said(q)[0] == "job outbox: failed"
    assert "job outbox: failed" not in said(q)[1:]
    assert MARKER not in "".join(said(q))


@pytest.mark.parametrize(("command", "taken"), [("run", True), ("status", False)])
def test_only_the_supervisor_takes_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, taken: bool
) -> None:
    """`status` runs beside the supervisor and must not take its files."""
    given: list[Path | None] = []
    monkeypatch.setattr(tq, "JOB_OUTBOX_DIR", tmp_path / "jobs")
    monkeypatch.setattr(tq, "OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(tq, "EXPORT_DIR", tmp_path / "export")

    class Stop(Exception):
        """Ends main right after the queue is made."""

    class Seen(tq.Queue):  # type: ignore[misc,name-defined]
        """Keeps what main passed."""

        def __init__(self, *args: object) -> None:
            super().__init__(*args)
            given.append(self.job_outbox_dir)
            raise Stop

    monkeypatch.setattr(tq, "Queue", Seen)
    monkeypatch.setattr(sys, "argv", ["task_queue", command, "--root", str(tmp_path / "q")])
    with pytest.raises(Stop):
        tq.main()
    assert given == [tmp_path / "jobs" if taken else None]
