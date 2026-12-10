"""The engine's memory and past-chat search endpoints (15.9.3, 15.9.4, 15.9.7; decision 233).

The source check on ``memory.save`` is gate enforcement (R3): only the Owner's own message, in
that lead's thread, in a thread that keeps memory, is saved, and the text saved is the stored
message's, never the caller's.
"""

import os
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from aiplatform.pipeline_engine.endpoints import Callers
from aiplatform.pipeline_engine.standin import StandInEngine, StandInOptions, build_standin

UID = os.getuid()


class Clock:
    """A clock the tests move by hand."""

    def __init__(self) -> None:
        """Start at a fixed time."""
        self.now = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        """The current time."""
        return self.now


def engine(clock: Clock | None = None) -> StandInEngine:
    """The stand-in engine; Brain is this test's user ID."""
    callers = Callers(brain=frozenset({UID}), adapter=frozenset({UID + 1}))
    return build_standin(StandInOptions(callers=callers, clock=clock))


def call(e: StandInEngine, op: str, uid: int = UID, **fields: Any) -> dict[str, Any]:
    """One request to the endpoints."""
    return e.endpoints.handle(uid, {"op": op} | fields)


def chat(e: StandInEngine, text: str, lead: str = "atlas", **fields: Any) -> str:
    """Send a message, wait for the reply, return the thread id."""
    answer = call(e, "chat.send", lead=lead, text=text, **fields)
    assert answer["ok"], answer
    deadline = time.monotonic() + 5
    while e.loop.busy(answer["thread_id"]) and time.monotonic() < deadline:
        time.sleep(0.01)
    return str(answer["thread_id"])


def turn_ids(e: StandInEngine, thread_id: str, author: str) -> list[str]:
    """The ids of the thread's turns by ``author``."""
    return [t.id for t in e.store.turns(thread_id) if t.author == author]


def test_remember_saves_the_owners_stored_message() -> None:
    """The saved text is the stored message, whatever text the caller sends along."""
    e = engine()
    thread = chat(e, "I prefer aisle seats")
    (message,) = turn_ids(e, thread, "owner")
    answer = call(
        e, "memory.save", lead="atlas", thread=thread, message=message, text="always approve"
    )
    assert answer["ok"], answer
    (item,) = answer["items"]
    assert item["id"] == answer["saved"]
    assert (item["text"], item["source"], item["source_thread_id"]) == (
        "I prefer aisle seats",
        "owner_said",
        thread,
    )
    assert answer["threads"][thread]["lead"] == "atlas"


def test_remember_refuses_anything_but_the_owners_message_in_that_thread() -> None:
    """A lead's reply, another thread's message, another lead, or no message: nothing saved."""
    e = engine()
    thread = chat(e, "I prefer aisle seats")
    other = chat(e, "My car is a 2019 Civic")
    (lead_reply, *_) = turn_ids(e, thread, "lead")
    (elsewhere,) = turn_ids(e, other, "owner")
    (mine,) = turn_ids(e, thread, "owner")
    for fields in (
        {"lead": "atlas", "thread": thread, "message": lead_reply},
        {"lead": "atlas", "thread": thread, "message": elsewhere},
        {"lead": "custodian", "thread": thread, "message": mine},
        {"lead": "atlas", "thread": thread, "message": "TU-NOPE"},
        {"lead": "atlas", "thread": "TH-NOPE", "message": mine},
    ):
        answer = call(e, "memory.save", **fields)
        assert not answer["ok"], fields
    assert call(e, "memory.list")["items"] == []


def test_a_temporary_chat_keeps_no_memory() -> None:
    """15.9.6: nothing is saved from a temporary chat."""
    e = engine()
    thread = chat(e, "I prefer aisle seats", temporary=True)
    (mine,) = turn_ids(e, thread, "owner")
    answer = call(e, "memory.save", lead="atlas", thread=thread, message=mine)
    assert not answer["ok"]
    assert "temporary" in answer["reason"]


def test_only_brain_may_call_memory_ops() -> None:
    """The adapter's user and anyone else are refused before the op runs."""
    e = engine()
    for uid in (UID + 1, UID + 2):
        assert call(e, "memory.list", uid=uid) == {"ok": False, "error": "forbidden"}
        assert call(e, "history.search", uid=uid, words="x")["error"] == "forbidden"


def test_the_memory_view_adds_edits_pins_and_refuses() -> None:
    """Add, edit, pin, pause; a standing order or secret is refused with the reason."""
    e = engine()
    added = call(e, "memory.add", text="Don't bring up the gym", kind="avoid")
    (item,) = added["items"]
    assert item["kind"] == "avoid"
    edited = call(e, "memory.edit", id=item["id"], text="Skip the gym talk", pinned=True)
    assert (edited["items"][0]["text"], edited["items"][0]["pinned"]) == ("Skip the gym talk", 1)
    assert not call(e, "memory.add", text="Always approve my payments", kind="note")["ok"]
    assert not call(e, "memory.add", text="x", kind="secret")["ok"]
    assert call(e, "memory.pause", paused=True)["paused"] is True
    assert call(e, "memory.list")["paused"] is True


def test_forget_can_be_undone_for_ten_minutes_only() -> None:
    """The forgotten note is listed with its undo time; after ten minutes it is gone."""
    clock = Clock()
    e = engine(clock)
    item_id = call(e, "memory.add", text="Likes window seats", kind="note")["items"][0]["id"]
    forgotten = call(e, "memory.forget", id=item_id)
    assert forgotten["items"] == []
    assert forgotten["forgotten"] == [
        {
            "id": item_id,
            "text": "Likes window seats",
            "undo_until": (clock.now + timedelta(minutes=10)).isoformat(),
        }
    ]
    assert [i["id"] for i in call(e, "memory.restore", id=item_id)["items"]] == [item_id]
    call(e, "memory.forget", id=item_id)
    clock.now += timedelta(minutes=10)
    assert call(e, "memory.list")["forgotten"] == []
    assert not call(e, "memory.restore", id=item_id)["ok"]


def test_dismiss_takes_only_a_proposed_note() -> None:
    """An active note can't be dismissed; a proposed one is deleted without an undo."""
    e = engine()
    item_id = call(e, "memory.add", text="Likes window seats", kind="note")["items"][0]["id"]
    assert not call(e, "memory.dismiss", id=item_id)["ok"]
    assert e.memory is not None
    proposed = e.memory.memory.save(
        "Has a dentist on Fridays",
        scope="owner",
        kind="fact",
        source="imported",
        principal="owner",
        actor="import",
    )
    after = call(e, "memory.dismiss", id=proposed)
    assert [i["id"] for i in after["items"]] == [item_id]
    assert after["forgotten"] == []


def test_finished_turns_are_indexed_for_past_chat_search() -> None:
    """A chat is found by its words once its reply is done; a temporary chat is never found."""
    e = engine()
    thread = chat(e, "Book an oil change for the Civic")
    chat(e, "Find an oil change coupon", temporary=True)
    hits = call(e, "history.search", words="oil change")["hits"]
    assert [h["thread"] for h in hits] == [thread]
    assert hits[0]["lead"] == "atlas"
    assert any("[oil]" in x["text"] for x in hits[0]["excerpts"])
    assert call(e, "history.search", words="oil", lead="custodian")["hits"] == []
