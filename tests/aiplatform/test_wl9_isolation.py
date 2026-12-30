"""Tests for LeadWeb lookup isolation with no-lookup reply."""

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import date

import pytest

from aiplatform.pipeline_engine.lead_web import (
    NOTHING,
    LeadWeb,
    WebToolError,
)
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.tool_server.identity import Identity
from aiplatform.web_lookup.rounds import Rounds


@dataclass
class _Capture:
    """Capture everything passed to a Rounds callback."""

    calls: list = field(default_factory=list)
    default: object = None

    def __call__(self, *args: object, **kwargs: object) -> object:
        """Record the call and return a value."""
        self.calls.append((args, kwargs))
        return self.default


def _make_writer_reply() -> str:
    """A reply that means 'nothing to look up'."""
    return json.dumps({"kind": "none"})


def _make_rounds(
    writer_reply: str,
) -> Rounds:
    """Build Rounds with callbacks that capture all calls."""
    writer = _Capture()
    writer.default = writer_reply
    reader = _Capture()
    reader.default = json.dumps({"settled": True, "answers": [], "points": []})
    call = _Capture()
    call.default = {"ok": True, "searched": ()}
    return Rounds(write=writer, reader=reader, call=call)


class TestWl9Isolation:
    """Verify LeadWeb lookup isolation with a no-lookup reply."""

    def test_no_lookup_does_not_inject_secrets(self) -> None:
        """WebToolError(NOTHING) with no secret leakage through callbacks."""
        db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        store = WorkStore(db)
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "NOTE-SECRET ARG-SECRET")
        store.add_turn(session, first.id, "lead", "REPLY-SECRET https://example.org/private")
        identity = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": first.id})
        rounds = _make_rounds(_make_writer_reply())
        lead = LeadWeb(store, rounds, lambda: date(2026, 12, 30))

        with pytest.raises(WebToolError, match=NOTHING):
            lead.lookup(identity, {})

        # The writer really ran
        assert len(rounds.write.calls) >= 1

        # No daemon calls
        assert len(rounds.call.calls) == 0

        # No reader calls
        assert len(rounds.reader.calls) == 0

        # No secret leakage in writer callback inputs
        writer_inputs = json.dumps(
            [{"args": str(a), "kwargs": str(k)} for a, k in rounds.write.calls]
        )
        assert "NOTE-SECRET" not in writer_inputs
        assert "ARG-SECRET" not in writer_inputs
        assert "REPLY-SECRET" not in writer_inputs
        assert "https://example.org/private" not in writer_inputs

        # No secret leakage in reader callback inputs
        reader_inputs = json.dumps(
            [{"args": str(a), "kwargs": str(k)} for a, k in rounds.reader.calls]
        )
        assert "NOTE-SECRET" not in reader_inputs
        assert "ARG-SECRET" not in reader_inputs
        assert "REPLY-SECRET" not in reader_inputs

        # No secret leakage in call callback inputs
        call_inputs = json.dumps([{"args": str(a), "kwargs": str(k)} for a, k in rounds.call.calls])
        assert "NOTE-SECRET" not in call_inputs
        assert "ARG-SECRET" not in call_inputs
        assert "REPLY-SECRET" not in call_inputs

        db.close()

    def test_writer_saw_owner_question(self) -> None:
        """Writer received the Owner's message text."""
        db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        store = WorkStore(db)
        thread = store.open_thread("atlas", "test")
        session = store.lead_session(thread, "full", "web")
        first = store.add_turn(session, None, "owner", "what is the weather")
        identity = Identity("atlas", "P01", "test", extra={"thread": thread, "turn": first.id})
        rounds = _make_rounds(_make_writer_reply())
        lead = LeadWeb(store, rounds, lambda: date(2026, 12, 30))

        with pytest.raises(WebToolError, match=NOTHING):
            lead.lookup(identity, {})

        # Writer ran at least once
        assert len(rounds.write.calls) >= 1

        # Writer's calls contain the Owner's question text
        writer_text = json.dumps([str(a) + str(k) for a, k in rounds.write.calls])
        assert "what is the weather" in writer_text

        db.close()
