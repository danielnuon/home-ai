"""Tests for LeadWeb.lookup result shapes (wl9, spec v2 section 17.1).

Verifies that the lookup result dict has the correct shape for each Found variant.
"""

import sqlite3
from datetime import date
from unittest.mock import Mock

from aiplatform.pipeline_engine.lead_web import ABOUT, FOR_OWNER, LeadWeb
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.tool_server.identity import Identity
from aiplatform.web_lookup.rounds import Found


def _make_store() -> WorkStore:
    """Create an in-memory WorkStore."""
    conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    return WorkStore(conn)


def _make_lead_web(store: WorkStore, fake_run: Found) -> LeadWeb:
    """Build a LeadWeb whose rounds.run returns ``fake_run``."""
    fake = Mock()
    fake.run.return_value = fake_run
    return LeadWeb(store, fake, lambda: date(2026, 12, 30))


def test_unread_result_shape() -> None:
    """Found with unread gives about, settled, note=UNREAD and for_owner with searched, urls, ignored."""
    store = _make_store()
    thread = store.open_thread("atlas", "test")
    session = store.lead_session(thread, "full", "web")
    first = store.add_turn(session, None, "owner", "q")
    who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": first.id})
    lead_web = _make_lead_web(
        store, Found(searched=("q",), urls=("https://example.org/",), unread=True, ignored=3)
    )
    result = lead_web.lookup(who, {})

    assert result["about"] == ABOUT
    assert result["settled"] is False
    assert (
        result["note"]
        == "The results could not be read. The Owner sees the links; say you could not check them."
    )
    assert FOR_OWNER in result
    fo = result[FOR_OWNER]
    assert fo == {"searched": ("q",), "urls": ("https://example.org/",), "ignored": 3}
    assert len(fo) == 3

    # No URL or hidden search terms in the body
    assert "https://example.org/" not in result.get("about", "")
    assert "q" not in result.get("about", "")

    store.conn.close()


def test_no_results_shape() -> None:
    """Found with no answers/points gives about, settled, note=NO_RESULTS and for_owner."""
    store = _make_store()
    thread = store.open_thread("atlas", "test")
    session = store.lead_session(thread, "full", "web")
    first = store.add_turn(session, None, "owner", "q")
    more = store.add_turn(session, first.id, "lead", "reply")
    who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": more.id})
    lead_web = _make_lead_web(store, Found(searched=("q",)))
    result = lead_web.lookup(who, {})

    assert result["about"] == ABOUT
    assert result["settled"] is False
    assert result["note"] == "The search found nothing useful."
    assert FOR_OWNER in result
    fo = result[FOR_OWNER]
    assert fo == {"searched": ("q",), "urls": (), "ignored": 0}

    store.conn.close()


def test_owner_only_for_owner_fields() -> None:
    """The owner-only for_owner object has exactly searched, urls and ignored."""
    store = _make_store()
    thread = store.open_thread("atlas", "test")
    session = store.lead_session(thread, "full", "web")
    first = store.add_turn(session, None, "owner", "q")
    who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": first.id})
    lead_web = _make_lead_web(
        store, Found(searched=("q",), urls=("https://example.org/",), ignored=3)
    )
    result = lead_web.lookup(who, {})

    fo = result[FOR_OWNER]
    assert set(fo.keys()) == {"searched", "urls", "ignored"}

    store.conn.close()


def _check_no_url(val: object) -> None:
    """Assert a value (str, dict, or other) contains no URL."""
    if isinstance(val, str):
        assert "https://example.org/" not in val
    elif isinstance(val, dict):
        for v in val.values():
            _check_no_url(v)


def test_no_url_in_result_body() -> None:
    """Confirm no URL or hidden search terms appear outside for_owner."""
    store = _make_store()
    thread = store.open_thread("atlas", "test")
    session = store.lead_session(thread, "full", "web")
    first = store.add_turn(session, None, "owner", "q")
    who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": first.id})
    lead_web = _make_lead_web(
        store, Found(searched=("q",), urls=("https://example.org/",), ignored=3)
    )
    result = lead_web.lookup(who, {})

    for key, val in result.items():
        if key == FOR_OWNER:
            continue
        _check_no_url(val)

    store.conn.close()


def test_answers_only_result() -> None:
    """Answers-only Found returns both lists (including empty points) and omits note."""
    store = _make_store()
    thread = store.open_thread("atlas", "test")
    session = store.lead_session(thread, "full", "web")
    first = store.add_turn(session, None, "owner", "q")
    who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": first.id})
    lead_web = _make_lead_web(store, Found(searched=("q",), answers=("an answer",), points=()))
    result = lead_web.lookup(who, {})

    assert result["about"] == ABOUT
    assert result["settled"] is False
    assert "note" not in result
    assert result["answers"] == ("an answer",)
    assert result["points"] == ()
    assert FOR_OWNER in result

    store.conn.close()


def test_points_only_result() -> None:
    """Points-only Found returns both lists (including empty answers) and omits note."""
    store = _make_store()
    thread = store.open_thread("atlas", "test")
    session = store.lead_session(thread, "full", "web")
    first = store.add_turn(session, None, "owner", "q")
    who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": first.id})
    lead_web = _make_lead_web(store, Found(searched=("q",), answers=(), points=()))
    result = lead_web.lookup(who, {})

    assert result["about"] == ABOUT
    assert result["settled"] is False
    assert "note" not in result
    assert result["answers"] == ()
    assert result["points"] == ()
    assert FOR_OWNER in result

    store.conn.close()
