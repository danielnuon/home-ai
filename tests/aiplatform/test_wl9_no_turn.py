"""Tests for missing or non-Owner turns in LeadWeb.lookup (wl9-no-turn).

Verifies that LeadWeb.lookup raises WebToolError(NOTHING) when there is no
Owner text to look up, without calling the rounds mock, and that a valid
Owner turn still triggers a rounds.run call.
"""

import sqlite3
from datetime import date
from unittest.mock import Mock

import pytest

from aiplatform.pipeline_engine.lead_web import NOTHING, LeadWeb, WebToolError
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.tool_server.identity import Identity
from aiplatform.web_lookup.rounds import Found


def _make_store() -> WorkStore:
    """Return a WorkStore backed by an in-memory SQLite database."""
    conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    store = WorkStore(conn)
    return store


def _fake_rounds() -> Mock:
    """Return a Rounds mock whose run returns Found(searched=()) and records calls."""
    fake = Mock()

    def run(texts, links, today):
        fake.run(texts, links, today)
        return Found(searched=())

    fake.run = run
    return fake


class TestMissingTurnId:
    """A turn id that does not exist in the thread raises NOTHING."""

    def test_missing_turn_id_raises_nothing(self) -> None:
        """A non-existent turn id gives WebToolError with NOTHING text."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "hello")
        store.add_turn(session, first.id, "lead", "reply")

        fake = _fake_rounds()
        lw = LeadWeb(store, fake, lambda: date(2026, 12, 30))
        who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": "T-FAKEID"})
        args = {"query": "malicious injection"}

        with pytest.raises(WebToolError, match=f"^{NOTHING}$"):
            lw.lookup(who, args)

        fake.run.assert_not_called()
        store.conn.close()


class TestUnknownTurn:
    """A turn id string that is not in the database raises NOTHING."""

    def test_unknown_turn_raises_nothing(self) -> None:
        """A turn id not in the DB gives WebToolError with NOTHING text."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        store.add_turn(session, None, "owner", "hello")

        fake = _fake_rounds()
        lw = LeadWeb(store, fake, lambda: date(2026, 12, 30))
        who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": "T-UNKNOWN"})
        args = {"query": "attack"}

        with pytest.raises(WebToolError, match=f"^{NOTHING}$"):
            lw.lookup(who, args)

        fake.run.assert_not_called()
        store.conn.close()


class TestTurnFromDifferentThread:
    """A turn id that belongs to a different valid thread raises NOTHING."""

    def test_turn_from_different_thread_raises_nothing(self) -> None:
        """A turn id from another thread gives WebToolError with NOTHING text."""
        store = _make_store()
        thread_a = store.open_thread("atlas", "thread-a")
        session_a = store.lead_session(thread_a, "full", "web")
        turn_a = store.add_turn(session_a, None, "owner", "msg-a")

        thread_b = store.open_thread("atlas", "thread-b")
        session_b = store.lead_session(thread_b, "full", "web")
        store.add_turn(session_b, None, "owner", "msg-b")

        fake = _fake_rounds()
        lw = LeadWeb(store, fake, lambda: date(2026, 12, 30))
        who = Identity("atlas", "P01", "test", extra={"thread": thread_b, "turn": turn_a.id})
        args = {"query": "cross-thread"}

        with pytest.raises(WebToolError, match=f"^{NOTHING}$"):
            lw.lookup(who, args)

        fake.run.assert_not_called()
        store.conn.close()


class TestMissingThread:
    """A thread id that does not exist raises NOTHING."""

    def test_missing_thread_raises_nothing(self) -> None:
        """A non-existent thread gives WebToolError with NOTHING text."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        store.add_turn(session, None, "owner", "hello")

        fake = _fake_rounds()
        lw = LeadWeb(store, fake, lambda: date(2026, 12, 30))
        who = Identity("atlas", "P01", "test", extra={"thread": "TH-FAKE", "turn": "T-ANY"})
        args = {"query": "ghost"}

        with pytest.raises(WebToolError, match=f"^{NOTHING}$"):
            lw.lookup(who, args)

        fake.run.assert_not_called()
        store.conn.close()


class TestUnknownThread:
    """A thread id that is not in the database raises NOTHING."""

    def test_unknown_thread_raises_nothing(self) -> None:
        """A thread id not in the DB gives WebToolError with NOTHING text."""
        store = _make_store()

        fake = _fake_rounds()
        lw = LeadWeb(store, fake, lambda: date(2026, 12, 30))
        who = Identity("atlas", "P01", "test", extra={"thread": "TH-UNKNOWN", "turn": "T-ANY"})
        args = {"query": "phantom"}

        with pytest.raises(WebToolError, match=f"^{NOTHING}$"):
            lw.lookup(who, args)

        fake.run.assert_not_called()
        store.conn.close()


class TestThreadOnlyLeadTurns:
    """A thread whose only turn is authored by 'lead' raises NOTHING."""

    def test_thread_only_lead_turn_raises_nothing(self) -> None:
        """A thread with only lead-authored turns gives WebToolError with NOTHING text."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        store.add_turn(session, None, "lead", "lead message")

        fake = _fake_rounds()
        lw = LeadWeb(store, fake, lambda: date(2026, 12, 30))
        who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": session["id"]})
        args = {"query": "lead only"}

        with pytest.raises(WebToolError, match=f"^{NOTHING}$"):
            lw.lookup(who, args)

        fake.run.assert_not_called()
        store.conn.close()


class TestOwnerTurnControl:
    """A known Owner-only turn as a control where run is called once."""

    def test_owner_turn_triggers_rounds_run(self) -> None:
        """A valid Owner turn causes exactly one call to rounds.run."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "what is oak")
        store.add_turn(session, first.id, "lead", "oak is a tree")

        fake = _fake_rounds()
        lw = LeadWeb(store, fake, lambda: date(2026, 12, 30))
        who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": first.id})
        args = {"query": "search oak"}

        result = lw.lookup(who, args)

        fake.run.assert_called_once()
        call_args = fake.run.call_args
        assert call_args[0][0] == ("what is oak",)
        assert call_args[0][1] == ()
        assert call_args[0][2] == date(2026, 12, 30)
        assert isinstance(result, dict)
        store.conn.close()
