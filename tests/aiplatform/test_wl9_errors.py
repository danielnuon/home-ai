"""Tests for error mapping in LeadWeb.lookup (task wl9-safe-errors)."""

import sqlite3
from datetime import date
from unittest.mock import Mock

import pytest

from aiplatform.pipeline_engine.lead_web import DOWN, NOTHING, LeadWeb
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.tool_server.identity import Identity
from aiplatform.web_lookup.rounds import DaemonRefused, Found, NothingToLookUp
from aiplatform.web_lookup.service import MESSAGES


def _make_store():
    """Create an in-memory WorkStore with a fresh connection."""
    conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    store = WorkStore(conn)
    return store


def _make_identity(thread_id, turn_id):
    """Build an Identity with the given thread and turn in extra."""
    return Identity("atlas", "P01", "test", extra={"thread": thread_id, "turn": turn_id})


def _make_lead_web(store):
    """Build a LeadWeb with a Mock rounds that returns Found(searched=())."""
    fake = Mock()
    fake.run.return_value = Found(searched=())
    return LeadWeb(store, fake, lambda: date(2026, 12, 30))


@pytest.mark.parametrize(
    "side_effect, expected_text",
    [
        (NothingToLookUp(), NOTHING),
        (DaemonRefused("limit"), MESSAGES["limit"]),
        (DaemonRefused("unknown-private-marker"), DOWN),
        (DaemonRefused(), DOWN),
        (RuntimeError("payload-private-marker https://example.org/sensitive"), DOWN),
    ],
    ids=[
        "nothing_to_look_up",
        "daemon_refused_limit",
        "daemon_refused_unknown_private",
        "daemon_refused_empty",
        "runtime_error_payload_private",
    ],
)
def test_lookup_errors_map_to_web_tool_error(side_effect, expected_text):
    """Each stub error from rounds.run maps to a WebToolError with the correct message."""
    store = _make_store()
    thread = store.open_thread("atlas", "test")
    session = store.lead_session(thread, "full", "web")
    first = store.add_turn(session, None, "owner", "What is the weather?")
    store.add_turn(session, first.id, "lead", "Searching...")

    fake = Mock()
    fake.run.side_effect = side_effect
    lead_web = LeadWeb(store, fake, lambda: date(2026, 12, 30))

    who = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": first.id})
    with pytest.raises(ValueError) as exc_info:
        lead_web.lookup(who, {})

    err = exc_info.value
    assert str(err) == expected_text
    assert err.__cause__ is None
    assert err.__suppress_context__ is True
    assert not hasattr(err, "markers") or getattr(err, "markers", None) is None
    assert not hasattr(err, "address") or getattr(err, "address", None) is None
    fake.run.assert_called_once()
    store.conn.close()
