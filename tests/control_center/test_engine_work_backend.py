"""Tests for EngineWork: threads from endpoints, everything else from inner."""

import os
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest

from control_center.backends.engine.work import NOT_YET, EngineWork
from control_center.backends.errors import ConflictError
from control_center.contract.work import ThreadsOverview


class FakeEndpoints:
    """Fake ChatEndpoints returning a fixed answer."""

    def __init__(self, answer: dict[str, Any]) -> None:
        """Store the answer and track calls."""
        self.answer = answer
        self.calls: list[tuple[int, dict[str, Any]]] = []

    def handle(self, uid: int, request: dict[str, Any]) -> dict[str, Any]:
        """Record the call and return the stored answer."""
        self.calls.append((uid, request))
        return self.answer


class FakeInner:
    """Fake PipelineEngine forwarding only directory()."""

    def __init__(self) -> None:
        """Track which methods were called."""
        self.asked: list[str] = []

    def directory(self) -> str:
        """Return a fixed directory string."""
        self.asked.append("directory")
        return "the directory"


OK_EMPTY = {"ok": True, "threads": []}


def _classify_thread(
    view: dict[str, Any],
    now: datetime,
) -> tuple[str, Any]:
    """Return (category, thread) for a single thread view.

    Categories are "open", "recently_resolved", or "archived".
    """
    from control_center.backends.engine.chat import thread_contract

    thread = thread_contract(view)
    state = view["state"]
    resolved_at = view.get("resolved_at")
    archived_at = view.get("archived_at")

    if state == "archived":
        return ("archived", thread)
    if state != "resolved":
        return ("open", thread)
    if archived_at is not None:
        return ("archived", thread)
    if resolved_at is None:
        return ("open", thread)
    resolved_dt = datetime.fromisoformat(resolved_at)
    if (now - resolved_dt).days <= 7:
        return ("recently_resolved", thread)
    return ("archived", thread)


def _make_overview(views: list[dict[str, Any]], now: datetime) -> ThreadsOverview:
    """Minimal overview implementation for testing EngineWork.threads()."""
    open_threads: list[Any] = []
    recently_resolved: list[Any] = []
    archived: list[Any] = []

    for view in views:
        category, thread = _classify_thread(view, now)
        if category == "open":
            open_threads.append(thread)
        elif category == "recently_resolved":
            recently_resolved.append(thread)
        else:
            archived.append(thread)

    return ThreadsOverview(
        open=open_threads,
        recently_resolved=recently_resolved,
        archived=archived,
    )


# Test 1: threads() with OK_EMPTY gives empty lists and correct endpoint call
def test_threads_empty() -> None:
    """threads() with OK_EMPTY gives empty open, recently_resolved, archived."""
    ep = FakeEndpoints(OK_EMPTY)
    engine = EngineWork(FakeInner(), ep)
    with patch("control_center.backends.engine.work.overview", _make_overview):
        result = engine.threads()
    assert result.open == []
    assert result.recently_resolved == []
    assert result.archived == []
    assert ep.calls == [(os.getuid(), {"op": "work.board"})]


# Test 2: ConflictError on ok=False answers
def test_threads_error_forbidden() -> None:
    """An ok=False answer with error raises ConflictError with that error."""
    ep = FakeEndpoints({"ok": False, "error": "forbidden"})
    engine = EngineWork(FakeInner(), ep)
    with pytest.raises(ConflictError) as exc_info:
        engine.threads()
    assert str(exc_info.value) == "forbidden"


def test_threads_error_with_reason() -> None:
    """An ok=False answer with reason uses reason, not error."""
    ep = FakeEndpoints({"ok": False, "error": "refused", "reason": "nope"})
    engine = EngineWork(FakeInner(), ep)
    with pytest.raises(ConflictError) as exc_info:
        engine.threads()
    assert str(exc_info.value) == "nope"


# Test 3: directory() is forwarded
def test_directory_forwarded() -> None:
    """directory() is forwarded to the inner backend."""
    inner = FakeInner()
    ep = FakeEndpoints(OK_EMPTY)
    engine = EngineWork(inner, ep)
    assert engine.directory() == "the directory"
    assert inner.asked == ["directory"]


# Test 4: resolve_thread, reopen_thread, move_thread raise ConflictError with NOT_YET
@pytest.mark.parametrize(
    "action",
    [
        lambda e: e.resolve_thread("TH-1"),
        lambda e: e.reopen_thread("TH-1"),
        lambda e: e.move_thread("TH-1", "spark"),
    ],
)
def test_resolve_reopen_move_not_yet(action: Any) -> None:
    """resolve_thread, reopen_thread, move_thread raise ConflictError with NOT_YET."""
    ep = FakeEndpoints(OK_EMPTY)
    engine = EngineWork(FakeInner(), ep)
    with pytest.raises(ConflictError) as exc_info:
        action(engine)
    assert str(exc_info.value) == NOT_YET


# Test 5: work_board() over mock inner backend with OK_EMPTY
def test_work_board_mock() -> None:
    """work_board() uses inner's board with threads from endpoints."""
    from control_center.backends.mock.engine import MockPipelineEngine
    from control_center.backends.mock.world import build_world
    from control_center.events import EventBus

    inner = MockPipelineEngine(build_world(EventBus(), live=False))
    ep = FakeEndpoints(OK_EMPTY)
    engine = EngineWork(inner, ep)
    with patch("control_center.backends.engine.work.overview", _make_overview):
        board = engine.work_board()
    assert board.threads.open == []
    assert board.items == inner.work_board().items
    assert board.ideas == inner.work_board().ideas
    assert board.leads == inner.work_board().leads


# Test 6: clock is used for recently_resolved vs archived
def test_clock_recently_resolved() -> None:
    """A resolved thread within 7 days is under recently_resolved."""

    def clock() -> datetime:
        """Return the reference time."""
        return datetime(2026, 12, 10, tzinfo=UTC)

    thread_view = {
        "id": "TH-9",
        "title": "Old",
        "lead": "atlas",
        "kind": "conversation",
        "state": "resolved",
        "data_class": "internal",
        "temporary": False,
        "learn": True,
        "parent_thread": None,
        "created": "2026-12-01T09:00:00+00:00",
        "last_activity": "2026-12-08T09:00:00+00:00",
        "outcome": "done",
        "resolved_at": "2026-12-08T09:00:00+00:00",
        "archived_at": None,
        "blocked_code": None,
        "waiting_on": None,
        "sessions": [],
    }
    ep = FakeEndpoints({"ok": True, "threads": [thread_view]})
    engine = EngineWork(FakeInner(), ep, clock=clock)
    with patch("control_center.backends.engine.work.overview", _make_overview):
        result = engine.threads()
    assert len(result.recently_resolved) == 1
    assert result.recently_resolved[0].id == "TH-9"
    assert result.open == []
    assert result.archived == []


def test_clock_archived() -> None:
    """A resolved thread 30+ days ago is under archived."""

    def clock() -> datetime:
        """Return the reference time, 30 days later."""
        return datetime(2026, 12, 10, tzinfo=UTC) + timedelta(days=30)

    thread_view = {
        "id": "TH-9",
        "title": "Old",
        "lead": "atlas",
        "kind": "conversation",
        "state": "resolved",
        "data_class": "internal",
        "temporary": False,
        "learn": True,
        "parent_thread": None,
        "created": "2026-12-01T09:00:00+00:00",
        "last_activity": "2026-12-08T09:00:00+00:00",
        "outcome": "done",
        "resolved_at": "2026-12-08T09:00:00+00:00",
        "archived_at": None,
        "blocked_code": None,
        "waiting_on": None,
        "sessions": [],
    }
    ep = FakeEndpoints({"ok": True, "threads": [thread_view]})
    engine = EngineWork(FakeInner(), ep, clock=clock)
    with patch("control_center.backends.engine.work.overview", _make_overview):
        result = engine.threads()
    assert len(result.archived) == 1
    assert result.archived[0].id == "TH-9"
    assert result.open == []
    assert result.recently_resolved == []


# Test 7: missing attribute on inner backend raises AttributeError
def test_missing_attribute() -> None:
    """A missing attribute on the inner backend raises AttributeError."""
    ep = FakeEndpoints(OK_EMPTY)
    engine = EngineWork(FakeInner(), ep)
    with pytest.raises(AttributeError):
        _ = engine.live_tasks
