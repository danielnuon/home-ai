"""Tests for LeadWeb.lookup result shapes (wl9)."""

import sqlite3
from datetime import date
from unittest.mock import Mock

from aiplatform.pipeline_engine.lead_web import (
    ABOUT,
    FOR_OWNER,
    LeadWeb,
)
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.tool_server.identity import Identity
from aiplatform.web_lookup.reading import Point
from aiplatform.web_lookup.rounds import Found


def _make_store():
    """Create an in-memory WorkStore."""
    conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    store = WorkStore(conn)
    return store, conn


def _make_identity(store, thread_id, turn):
    """Build an Identity with thread and turn in extra."""
    return Identity("atlas", "P01", "test", extra={"thread": thread_id, "turn": turn.id})


def test_search_result_has_correct_shape():
    """A search lookup returns the expected dict with FOR_OWNER and model keys."""
    store, conn = _make_store()
    thread_id = store.open_thread("atlas", "test")
    session = store.lead_session(thread_id, "full", "web")
    first = store.add_turn(session, None, "owner", "What is the short fact?")

    fake = Mock()
    fake.run.return_value = Found(
        searched=("search-only",),
        urls=("https://example.org/page",),
        answers=("checked answer",),
        points=(Point("short fact", 1),),
        settled=True,
        ignored=2,
    )

    who = _make_identity(store, thread_id, first)
    lead = LeadWeb(store, fake, lambda: date(2026, 12, 30))
    result = lead.lookup(who, {})

    assert result[FOR_OWNER] == {
        "searched": ("search-only",),
        "urls": ("https://example.org/page",),
        "ignored": 2,
    }
    assert result["about"] == ABOUT
    assert result["settled"] is True
    assert result["answers"] == ("checked answer",)
    assert result["points"] == [{"text": "short fact", "source": 1}]
    assert "search-only" not in result["about"]
    assert "https://example.org/page" not in result["about"]
    conn.close()


def test_weather_result_has_correct_shape():
    """A weather lookup returns the expected dict with about and weather keys."""
    store, conn = _make_store()
    thread_id = store.open_thread("atlas", "test")
    session = store.lead_session(thread_id, "full", "web")
    first = store.add_turn(session, None, "owner", "Weather in Springfield?")

    fake = Mock()
    fake.run.return_value = Found(
        searched=("weather in Springfield",),
        urls=("https://weather.example",),
        forecast={
            "place": "Springfield",
            "temperature": "42 °F",
        },
        settled=True,
        ignored=0,
    )

    who = _make_identity(store, thread_id, first)
    lead = LeadWeb(store, fake, lambda: date(2026, 12, 30))
    result = lead.lookup(who, {})

    assert result[FOR_OWNER] == {
        "searched": ("weather in Springfield",),
        "urls": ("https://weather.example",),
        "ignored": 0,
    }
    assert result["about"] == ABOUT
    assert result["weather"]["place"] == "Springfield"
    assert result["weather"]["temperature"] == "42 °F"
    conn.close()


def test_search_result_no_search_in_model():
    """Neither search terms nor source URL appear in the about text."""
    store, conn = _make_store()
    thread_id = store.open_thread("atlas", "test")
    session = store.lead_session(thread_id, "full", "web")
    first = store.add_turn(session, None, "owner", "Look up the fact.")

    fake = Mock()
    fake.run.return_value = Found(
        searched=("search-only",),
        urls=("https://example.org/page",),
        answers=("checked answer",),
        points=(Point("short fact", 1),),
        settled=True,
        ignored=2,
    )

    who = _make_identity(store, thread_id, first)
    lead = LeadWeb(store, fake, lambda: date(2026, 12, 30))
    result = lead.lookup(who, {})

    assert "search-only" not in result["about"]
    assert "https://example.org/page" not in result["about"]
    conn.close()


def test_weather_result_owns_only_keys():
    """The weather result contains only owner-only keys besides about and weather."""
    store, conn = _make_store()
    thread_id = store.open_thread("atlas", "test")
    session = store.lead_session(thread_id, "full", "web")
    first = store.add_turn(session, None, "owner", "Weather in Springfield?")

    fake = Mock()
    fake.run.return_value = Found(
        searched=("weather in Springfield",),
        urls=("https://weather.example",),
        forecast={
            "place": "Springfield",
            "temperature": "42 °F",
        },
        settled=True,
        ignored=0,
    )

    who = _make_identity(store, thread_id, first)
    lead = LeadWeb(store, fake, lambda: date(2026, 12, 30))
    result = lead.lookup(who, {})

    assert set(result.keys()) == {FOR_OWNER, "about", "weather"}
    conn.close()
