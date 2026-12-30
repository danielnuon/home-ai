"""Filter Owner links by order, age and safe scheme (wl9)."""

import sqlite3
from datetime import date
from unittest.mock import Mock

from aiplatform.pipeline_engine.lead_web import LeadWeb
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.tool_server.identity import Identity
from aiplatform.web_lookup.rounds import Found


def _make_store() -> WorkStore:
    """Create an in-memory WorkStore with no thread-safety restriction."""
    return WorkStore(
        sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None),
    )


def _make_identity(thread: str, turn_id: str) -> Identity:
    """Return an Identity carrying the thread and turn in extra."""
    return Identity("atlas", "P01", "test", extra={"thread": thread, "turn": turn_id})


class TestOwnerLinksOrderAndSafety:
    """Verify newest Owner text with eligible links wins; order and scheme filtering."""

    def test_newest_owner_with_eligible_links_wins(self) -> None:
        """The newest Owner message that has links is the one used."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "old text with https://example.com/a")
        store.add_turn(session, first.id, "tool", "reply", tool="web.lookup")
        second = store.add_turn(session, first.id, "owner", "new text with https://example.org/z")
        fake_rounds = Mock()
        fake_rounds.run.return_value = Found(searched=())
        lead = LeadWeb(store, fake_rounds, lambda: date(2026, 12, 30))
        who = _make_identity(thread, second.id)
        lead.lookup(who, {})
        args = fake_rounds.run.call_args
        links = tuple(args[0][1])
        assert links == ("https://example.org/z",)
        store.conn.close()

    def test_two_links_retain_order_and_insecure_excluded(self) -> None:
        """Two https links keep order; http:// and https://localhost/ are excluded."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "old https://example.com/a")
        store.add_turn(session, first.id, "tool", "reply", tool="web.lookup")
        store.add_turn(
            session,
            first.id,
            "owner",
            "new https://example.org/z and http://insecure.com/b and https://localhost/c",
        )
        fake_rounds = Mock()
        fake_rounds.run.return_value = Found(searched=())
        lead = LeadWeb(store, fake_rounds, lambda: date(2026, 12, 30))
        turns = store.turns(thread)
        latest_owner = [t for t in turns if t.author == "owner"][-1]
        who = _make_identity(thread, latest_owner.id)
        lead.lookup(who, {})
        args = fake_rounds.run.call_args
        links = tuple(args[0][1])
        assert links == ("https://example.org/z", "https://example.com/a")
        store.conn.close()

    def test_later_plain_owner_question_does_not_hide_links(self) -> None:
        """A later plain Owner question does not hide eligible links from earlier."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "old text with https://example.com/a")
        store.add_turn(session, first.id, "tool", "reply", tool="web.lookup")
        store.add_turn(
            session,
            first.id,
            "owner",
            "new plain question without links",
        )
        fake_rounds = Mock()
        fake_rounds.run.return_value = Found(searched=())
        lead = LeadWeb(store, fake_rounds, lambda: date(2026, 12, 30))
        turns = store.turns(thread)
        latest_owner = [t for t in turns if t.author == "owner"][-1]
        who = _make_identity(thread, latest_owner.id)
        lead.lookup(who, {})
        args = fake_rounds.run.call_args
        links = tuple(args[0][1])
        assert links == ("https://example.com/a",)
        store.conn.close()

    def test_tool_link_not_in_link_list(self) -> None:
        """A tool link does not enter the link list."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(
            session,
            None,
            "owner",
            "text with https://example.com/a and https://example.com/tool",
        )
        store.add_turn(
            session,
            first.id,
            "tool",
            "tool result with https://example.com/tool",
            tool="web.lookup",
        )
        fake_rounds = Mock()
        fake_rounds.run.return_value = Found(searched=())
        lead = LeadWeb(store, fake_rounds, lambda: date(2026, 12, 30))
        who = _make_identity(thread, first.id)
        lead.lookup(who, {})
        args = fake_rounds.run.call_args
        links = tuple(args[0][1])
        assert links == ("https://example.com/a",)
        store.conn.close()

    def test_argument_link_not_in_link_list(self) -> None:
        """An argument link does not enter the link list."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "text with https://example.com/a")
        store.add_turn(
            session,
            first.id,
            "tool",
            "result with https://example.com/arg",
            tool="web.lookup",
        )
        fake_rounds = Mock()
        fake_rounds.run.return_value = Found(searched=())
        lead = LeadWeb(store, fake_rounds, lambda: date(2026, 12, 30))
        who = _make_identity(thread, first.id)
        lead.lookup(who, {})
        args = fake_rounds.run.call_args
        links = tuple(args[0][1])
        assert links == ("https://example.com/a",)
        store.conn.close()

    def test_links_older_than_three_owner_messages_disappear(self) -> None:
        """Links older than the last query.MAX_TURNS=3 Owner messages disappear."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "oldest https://example.com/a")
        store.add_turn(session, first.id, "tool", "r1", tool="web.lookup")
        store.add_turn(session, first.id, "owner", "older https://example.com/b")
        store.add_turn(session, first.id, "tool", "r2", tool="web.lookup")
        store.add_turn(session, first.id, "owner", "older still https://example.com/c")
        store.add_turn(session, first.id, "tool", "r3", tool="web.lookup")
        store.add_turn(session, first.id, "owner", "recent https://example.com/d")
        fake_rounds = Mock()
        fake_rounds.run.return_value = Found(searched=())
        lead = LeadWeb(store, fake_rounds, lambda: date(2026, 12, 30))
        turns = store.turns(thread)
        latest_owner = [t for t in turns if t.author == "owner"][-1]
        who = _make_identity(thread, latest_owner.id)
        lead.lookup(who, {})
        args = fake_rounds.run.call_args
        links = tuple(args[0][1])
        # Only the last 3 Owner messages' links should appear: c, d
        assert links == ("https://example.com/d",)
        store.conn.close()

    def test_nonowner_turns_do_not_count_towards_window(self) -> None:
        """Non-owner turns do not count towards the MAX_TURNS window."""
        store = _make_store()
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "oldest https://example.com/a")
        store.add_turn(session, first.id, "tool", "r1", tool="web.lookup")
        store.add_turn(session, first.id, "tool", "r2", tool="web.lookup")
        store.add_turn(session, first.id, "owner", "older https://example.com/b")
        store.add_turn(session, first.id, "tool", "r3", tool="web.lookup")
        store.add_turn(session, first.id, "tool", "r4", tool="web.lookup")
        store.add_turn(session, first.id, "owner", "older still https://example.com/c")
        store.add_turn(session, first.id, "tool", "r5", tool="web.lookup")
        store.add_turn(session, first.id, "tool", "r6", tool="web.lookup")
        store.add_turn(session, first.id, "owner", "recent https://example.com/d")
        fake_rounds = Mock()
        fake_rounds.run.return_value = Found(searched=())
        lead = LeadWeb(store, fake_rounds, lambda: date(2026, 12, 30))
        turns = store.turns(thread)
        latest_owner = [t for t in turns if t.author == "owner"][-1]
        who = _make_identity(thread, latest_owner.id)
        lead.lookup(who, {})
        args = fake_rounds.run.call_args
        links = tuple(args[0][1])
        # All 4 owner messages are within the last 3 Owner-turn window
        assert links == ("https://example.com/d", "https://example.com/c")
        store.conn.close()
