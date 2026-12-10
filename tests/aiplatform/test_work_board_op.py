"""Test the engine's work.board op (ChatEndpoints._board)."""

import sqlite3
from typing import Any

from aiplatform.pipeline_engine.endpoints import Callers, ChatEndpoints
from aiplatform.pipeline_engine.store import WorkStore


class Audit:
    """An audit sink that records events."""

    def __init__(self) -> None:
        """Start empty."""
        self.records: list[dict[str, Any]] = []

    def emit(self, record: dict[str, Any]) -> None:
        """Append a record."""
        self.records.append(record)


class Loop:
    """A minimal loop that holds a store."""

    def __init__(self, store: WorkStore) -> None:
        """Hold the store."""
        self.store = store


def endpoints() -> tuple[ChatEndpoints, WorkStore, Audit]:
    """Create endpoints, store, and audit."""
    store = WorkStore(sqlite3.connect(":memory:", check_same_thread=False))
    audit = Audit()
    callers = Callers(brain=frozenset({7}), adapter=frozenset({9}))
    return ChatEndpoints(Loop(store), callers, audit), store, audit  # type: ignore[arg-type]


def test_empty_board() -> None:
    """1. With no threads, uid 7 gets {"ok": True, "threads": []}."""
    ep, _store, _audit = endpoints()
    result = ep.handle(7, {"op": "work.board"})
    assert result == {"ok": True, "threads": []}


def test_one_thread() -> None:
    """2. One thread: one view with expected fields."""
    ep, store, _audit = endpoints()
    store.open_thread("atlas", "Pay rent")
    result = ep.handle(7, {"op": "work.board"})
    assert result["ok"] is True
    assert len(result["threads"]) == 1
    t = result["threads"][0]
    assert t["title"] == "Pay rent"
    assert t["lead"] == "atlas"
    assert t["state"] == "idle"
    assert t["temporary"] is False
    assert t["resolved_at"] is None
    assert t["sessions"] == []
    expected_keys = {
        "id",
        "title",
        "lead",
        "kind",
        "state",
        "data_class",
        "temporary",
        "learn",
        "parent_thread",
        "created",
        "last_activity",
        "outcome",
        "resolved_at",
        "archived_at",
        "blocked_code",
        "waiting_on",
        "sessions",
    }
    assert set(t.keys()) == expected_keys


def test_forbidden_uids() -> None:
    """3. uid 8 and adapter uid 9 get forbidden."""
    ep, _store, audit = endpoints()
    result = ep.handle(8, {"op": "work.board"})
    assert result == {"ok": False, "error": "forbidden"}
    assert audit.records == [{"event": "engine.refused", "op": "work.board", "uid": 8}]
    audit.records.clear()
    result = ep.handle(9, {"op": "work.board"})
    assert result == {"ok": False, "error": "forbidden"}
    assert audit.records == [{"event": "engine.refused", "op": "work.board", "uid": 9}]


def test_temporary_and_unknown_lead_excluded() -> None:
    """4. Temporary threads and unknown leads are left out."""
    ep, store, _audit = endpoints()
    store.open_thread("atlas", "Pay rent")
    store.open_thread("atlas", "Temp chat", temporary=True)
    try:
        store.open_thread("nobody", "X")
    except ValueError:
        store.conn.execute(
            "INSERT INTO threads (id, kind, lead, data_class, principal, "
            "created, last_activity, opened_via, title, temporary, learn, "
            "parent_thread) VALUES (?, 'conversation', 'nobody', 'internal', "
            "'owner', '2020-01-01T00:00:00+00:00', '2020-01-01T00:00:00+00:00', "
            "'web_chat', 'X', 0, 1, NULL)",
            ("TH-XXXXXX",),
        )
    result = ep.handle(7, {"op": "work.board"})
    assert result["ok"] is True
    assert len(result["threads"]) == 1
    assert result["threads"][0]["title"] == "Pay rent"


def test_multiple_leads() -> None:
    """5. Threads of different leads are all listed."""
    ep, store, _audit = endpoints()
    store.open_thread("atlas", "A")
    store.open_thread("spark", "S")
    store.open_thread("custodian", "C")
    result = ep.handle(7, {"op": "work.board"})
    assert result["ok"] is True
    assert len(result["threads"]) == 3
    leads = {t["lead"] for t in result["threads"]}
    assert leads == {"atlas", "spark", "custodian"}


def test_resolved_thread() -> None:
    """6. A resolved thread is listed with state == 'resolved' and resolved_at."""
    ep, store, _audit = endpoints()
    thread_id = store.open_thread("atlas", "Pay rent")
    store.resolve(thread_id, "done", "owner")
    result = ep.handle(7, {"op": "work.board"})
    assert result["ok"] is True
    assert len(result["threads"]) == 1
    t = result["threads"][0]
    assert t["state"] == "resolved"
    assert t["resolved_at"] is not None
    assert isinstance(t["resolved_at"], str)


def test_newest_first() -> None:
    """7. Threads come newest last_activity first."""
    ep, store, _audit = endpoints()
    first = store.open_thread("atlas", "First")
    second = store.open_thread("atlas", "Second")
    store.conn.execute(
        "UPDATE threads SET last_activity = ? WHERE id = ?",
        ("2020-01-01T00:00:00+00:00", first),
    )
    result = ep.handle(7, {"op": "work.board"})
    assert result["ok"] is True
    assert len(result["threads"]) == 2
    assert result["threads"][0]["id"] == second
    assert result["threads"][1]["id"] == first
