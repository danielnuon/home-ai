"""Tests for Ideas.history decision log."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.ideation.ideas import Ideas


@pytest.fixture
def ideas() -> Ideas:
    """An Ideas over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Ideas(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def test_new_idea_history(ideas: Ideas) -> None:
    """A new idea's history is one dict with capture action."""
    idea_id = ideas.create("demo", "Demo")
    hist = ideas.history(idea_id)
    assert len(hist) == 1
    entry = hist[0]
    assert entry == {
        "action": "capture",
        "from_state": None,
        "to_state": "CAPTURED",
        "owner_ref": None,
        "evidence_path": None,
        "reason": "",
        "at": "2026-12-10T12:00:00+00:00",
    }


def test_after_confirm(ideas: Ideas) -> None:
    """After confirm the second entry has action confirm and owner_ref msg-1."""
    idea_id = ideas.create("demo", "Demo")
    ideas.confirm(idea_id, "msg-1")
    hist = ideas.history(idea_id)
    assert len(hist) == 2
    entry = hist[1]
    assert entry["action"] == "confirm"
    assert entry["from_state"] == "CAPTURED"
    assert entry["to_state"] == "CAPTURED"
    assert entry["owner_ref"] == "msg-1"


def test_after_park(ideas: Ideas) -> None:
    """After park the last entry has action park, to_state PARKED and reason stripped."""
    idea_id = ideas.create("demo", "Demo")
    ideas.park(idea_id, owner_ref="msg-2", reason=" later ")
    hist = ideas.history(idea_id)
    entry = hist[-1]
    assert entry["action"] == "park"
    assert entry["to_state"] == "PARKED"
    assert entry["reason"] == "later"


def test_order_oldest_first(ideas: Ideas) -> None:
    """Order is oldest first: actions are capture, confirm, park."""
    idea_id = ideas.create("demo", "Demo")
    ideas.confirm(idea_id, "msg-1")
    ideas.park(idea_id, owner_ref="msg-2", reason="later")
    hist = ideas.history(idea_id)
    actions = [entry["action"] for entry in hist]
    assert actions == ["capture", "confirm", "park"]


def test_unknown_idea_raises_keyerror(ideas: Ideas) -> None:
    """History for a non-existent idea raises KeyError."""
    with pytest.raises(KeyError):
        ideas.history("IDEA-NOPE")


def test_two_ideas_histories_dont_mix(ideas: Ideas) -> None:
    """Two ideas' histories do not mix."""
    id1 = ideas.create("demo1", "Demo1")
    id2 = ideas.create("demo2", "Demo2")
    ideas.confirm(id1, "msg-1")
    hist1 = ideas.history(id1)
    hist2 = ideas.history(id2)
    assert len(hist1) == 2
    assert len(hist2) == 1
    assert hist1[1]["action"] == "confirm"
    assert hist2[0]["action"] == "capture"
