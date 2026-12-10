"""Tests for Ideas.set_flag: pause, unpause, withdraw, reopen."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.ideation.ideas import IdeaError, Ideas


@pytest.fixture
def ideas() -> Ideas:
    """An Ideas over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Ideas(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def test_pause_sets_flag_and_logs_event(ideas: Ideas) -> None:
    """Pause an idea sets paused=True and logs a pause event."""
    idea_id = ideas.create("demo", "Demo")
    ideas.set_flag(idea_id, "paused", True, owner_ref="m")
    idea = ideas.get(idea_id)
    assert idea.paused is True
    hist = ideas.history(idea_id)
    pause_events = [e for e in hist if e["action"] == "pause"]
    assert len(pause_events) == 1
    assert pause_events[0]["from_state"] == "CAPTURED"
    assert pause_events[0]["to_state"] == "CAPTURED"


def test_confirm_refuses_paused_idea(ideas: Ideas) -> None:
    """Confirming a paused idea raises IdeaError matching paused."""
    idea_id = ideas.create("demo", "Demo")
    ideas.set_flag(idea_id, "paused", True, owner_ref="m")
    with pytest.raises(IdeaError, match="paused"):
        ideas.confirm(idea_id, "m")
    ideas.set_flag(idea_id, "paused", False, owner_ref="m")
    ideas.confirm(idea_id, "m")


def test_withdraw_reopen_roundtrip(ideas: Ideas) -> None:
    """Withdraw then reopen round-trips withdrawn and logs events."""
    idea_id = ideas.create("demo", "Demo")
    ideas.set_flag(idea_id, "withdrawn", True, owner_ref="m")
    idea = ideas.get(idea_id)
    assert idea.withdrawn is True
    hist = ideas.history(idea_id)
    withdraw_events = [e for e in hist if e["action"] == "withdraw"]
    assert len(withdraw_events) == 1
    ideas.set_flag(idea_id, "withdrawn", False, owner_ref="m")
    idea = ideas.get(idea_id)
    assert idea.withdrawn is False
    hist = ideas.history(idea_id)
    reopen_events = [e for e in hist if e["action"] == "reopen"]
    assert len(reopen_events) == 1


def test_pause_withdrawn_raises(ideas: Ideas) -> None:
    """Pausing a withdrawn idea raises IdeaError."""
    idea_id = ideas.create("demo", "Demo")
    ideas.set_flag(idea_id, "withdrawn", True, owner_ref="m")
    with pytest.raises(IdeaError, match="cannot pause"):
        ideas.set_flag(idea_id, "paused", True, owner_ref="m")


def test_no_change_raises(ideas: Ideas) -> None:
    """Setting a flag to its current value raises IdeaError."""
    idea_id = ideas.create("demo", "Demo")
    ideas.set_flag(idea_id, "paused", True, owner_ref="m")
    with pytest.raises(IdeaError, match="no change"):
        ideas.set_flag(idea_id, "paused", True, owner_ref="m")


def test_unknown_flag_and_sql_injection(ideas: Ideas) -> None:
    """Unknown flag and SQL-injection flag raise IdeaError; table still exists."""
    idea_id = ideas.create("demo", "Demo")
    with pytest.raises(IdeaError, match="unknown flag"):
        ideas.set_flag(idea_id, "state", True, owner_ref="m")
    with pytest.raises(IdeaError, match="unknown flag"):
        ideas.set_flag(idea_id, "paused; DROP TABLE ideas", True, owner_ref="m")
    # Table still exists
    ideas.get(idea_id)


def test_blank_owner_ref_raises(ideas: Ideas) -> None:
    """Blank owner_ref raises IdeaError."""
    idea_id = ideas.create("demo", "Demo")
    with pytest.raises(IdeaError, match="owner_ref"):
        ideas.set_flag(idea_id, "paused", True, owner_ref="")


def test_killed_idea_refuses_flags(ideas: Ideas) -> None:
    """A killed idea refuses every flag change."""
    idea_id = ideas.create("demo", "Demo")
    ideas.kill(idea_id, owner_ref="m", reason="done")
    with pytest.raises(IdeaError, match="closed"):
        ideas.set_flag(idea_id, "paused", True, owner_ref="m")
    with pytest.raises(IdeaError, match="closed"):
        ideas.set_flag(idea_id, "withdrawn", True, owner_ref="m")


def test_unknown_id_raises_keyerror(ideas: Ideas) -> None:
    """Unknown id raises KeyError."""
    with pytest.raises(KeyError):
        ideas.set_flag("nonexistent", "paused", True, owner_ref="m")
