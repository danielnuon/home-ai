"""The queue collects Brain's decisions on every pass (ob5)."""

import importlib.util
import plistlib
import sys
from pathlib import Path
from typing import Protocol

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", LOCAL_CODER / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

MARKER = "made-up-marker"


class _QueueRoot(Protocol):
    """Private protocol for the queue root."""

    root: Path


@pytest.fixture
def q(tmp_path: Path) -> tq.Queue:
    """A queue with an empty outbox."""
    (tmp_path / "outbox").mkdir()
    return tq.Queue(tmp_path / "q", outbox_dir=tmp_path / "outbox")


def said(q: tq.Queue) -> list[str]:
    """The supervisor's log without its times."""
    path = q.root / "logs" / "supervisor.log"
    lines = path.read_text().splitlines() if path.exists() else []
    return [line.split(" ", 1)[1] for line in lines]


def test_a_request_becomes_a_work_item(q: tq.Queue) -> None:
    """Also when no task is waiting."""
    (q.outbox_dir / "idea-a.request.md").write_text("Build a thing")
    tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)
    assert (q.root / "work" / "idea-a" / "request.md").read_text() == "Build a thing"
    assert "idea-a: took request.md" in said(q)


def test_decisions_come_before_new_tasks(q: tq.Queue, monkeypatch: pytest.MonkeyPatch) -> None:
    """The outbox first, then the inbox, once per pass."""
    order: list[str] = []
    monkeypatch.setattr(tq, "_collect_decisions", lambda _q: order.append("outbox"))
    monkeypatch.setattr(q, "ingest", lambda: order.append("inbox"))
    tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)
    assert order == ["outbox", "inbox"]


def test_without_an_outbox_nothing_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A queue in a test never touches the real folder."""
    calls: list[object] = []
    monkeypatch.setattr(tq.outbox, "collect", lambda *args: calls.append(args) or [])
    tq._collect_decisions(tq.Queue(tmp_path / "q"))
    assert calls == []


@pytest.mark.parametrize("error", [PermissionError(MARKER), ValueError(MARKER)])
def test_an_outbox_that_cannot_be_read(
    q: tq.Queue, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """The queue goes on, and the log says so once and without the error's text."""

    def broken(*_args: object) -> list[str]:
        """Fail as an unreadable folder does."""
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(tq.outbox, "collect", broken)
        tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)
        tq._collect_decisions(q)
        assert said(q) == ["outbox: failed"]
    tq._collect_decisions(q)
    monkeypatch.setattr(tq.outbox, "collect", broken)
    tq._collect_decisions(q)
    assert said(q) == ["outbox: failed"] * 2


def test_a_line_is_not_repeated_on_the_next_pass(
    q: tq.Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A full disk must not fill further with the same line every ten seconds."""
    passes = [["a: failed"], ["a: failed", "b: took"], ["b: took", "a: failed"], [], ["a: failed"]]
    monkeypatch.setattr(tq.outbox, "collect", lambda *_args: passes.pop(0))
    while passes:
        tq._collect_decisions(q)
    assert said(q) == ["a: failed", "b: took", "a: failed"]


@pytest.mark.parametrize(("command", "read"), [("run", True), ("status", False)])
def test_only_the_supervisor_reads_the_outbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, read: bool
) -> None:
    """`status` runs beside the supervisor and must not take its files."""
    outbox = tmp_path / "outbox"
    outbox.mkdir()
    (outbox / "idea-a.request.md").write_text("Build a thing")
    monkeypatch.setattr(tq, "OUTBOX_DIR", outbox)
    monkeypatch.setattr(tq, "JOB_OUTBOX_DIR", tmp_path / "jobs")
    monkeypatch.setattr(tq, "EXPORT_DIR", tmp_path / "export")
    monkeypatch.setattr(tq, "Window", lambda _q: None)
    plan_work_calls: list[bool] = []
    plan_root: Path | None = None

    def _record_plan_work(q: _QueueRoot) -> None:
        """Record whether the synthetic request already exists in work."""
        nonlocal plan_root
        plan_root = q.root
        plan_work_calls.append((q.root / "work" / "idea-a" / "request.md").exists())

    monkeypatch.setattr(tq, "plan_work", _record_plan_work)
    monkeypatch.setattr(tq, "update_ready", lambda _worktree: None)
    monkeypatch.setattr(sys, "argv", ["task_queue", command, "--root", str(tmp_path / "q")])
    tq.main()
    assert (outbox / "idea-a.request.md").exists() is not read
    assert (tmp_path / "q" / "work" / "idea-a").exists() is read
    assert plan_work_calls == ([True] if command == "run" else [])
    assert plan_root is not None if command == "run" else plan_root is None
    assert not list((tmp_path / "q" / "tasks").glob("*.md"))


def test_a_decision_wakes_the_queue() -> None:
    """The LaunchAgent watches the folder that Brain writes to."""
    text = (LOCAL_CODER / "com.aiplatform.local-queue.plist").read_bytes()
    assert plistlib.loads(text)["WatchPaths"] == [
        "OWNER_HOME/home-ai/queue/inbox",
        "OWNER_HOME/home-ai/queue/control",
        tq.outbox.OUTBOX,
        tq.job_requests.JOB_OUTBOX,
    ]
