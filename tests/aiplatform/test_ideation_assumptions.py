"""Tests for Ideas.add_assumption (spec 16, decision 237)."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.ideation.ideas import IdeaError, Ideas


@pytest.fixture
def ideas() -> Ideas:
    """An Ideas over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Ideas(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def test_add_assumption_returns_id_and_stores(ideas: Ideas) -> None:
    """Basic add_assumption returns a valid id and stores stripped text."""
    idea_id = ideas.create("demo", "Demo")
    aid = ideas.add_assumption(idea_id, " people pay ", "high", "E1")
    assert aid.startswith("A-") and len(aid) == 8
    assumptions = ideas.assumptions(idea_id)
    assert len(assumptions) == 1
    a = assumptions[0]
    assert a.id == aid
    assert a.impact == "high"
    assert a.grade == "E1"
    assert a.accepted_by_owner is False
    row = ideas.conn.execute("SELECT text FROM assumptions WHERE id = ?", (aid,)).fetchone()
    assert row["text"] == "people pay"


def test_add_assumption_default_grade(ideas: Ideas) -> None:
    """add_assumption without grade defaults to E0."""
    idea_id = ideas.create("demo", "Demo")
    ideas.add_assumption(idea_id, "some text", "low")
    assumptions = ideas.assumptions(idea_id)
    assert assumptions[0].grade == "E0"


def test_add_assumption_invalid_impact(ideas: Ideas) -> None:
    """Impact 'High' and 'critical' raise IdeaError."""
    idea_id = ideas.create("demo", "Demo")
    with pytest.raises(IdeaError):
        ideas.add_assumption(idea_id, "text", "High", "E0")
    with pytest.raises(IdeaError):
        ideas.add_assumption(idea_id, "text", "critical", "E0")
    assert ideas.assumptions(idea_id) == []


def test_add_assumption_invalid_grade(ideas: Ideas) -> None:
    """Grade 'E4' raises IdeaError."""
    idea_id = ideas.create("demo", "Demo")
    with pytest.raises(IdeaError):
        ideas.add_assumption(idea_id, "text", "low", "E4")
    assert ideas.assumptions(idea_id) == []


def test_add_assumption_blank_text(ideas: Ideas) -> None:
    """Text that is only whitespace raises IdeaError."""
    idea_id = ideas.create("demo", "Demo")
    with pytest.raises(IdeaError):
        ideas.add_assumption(idea_id, "  ", "low", "E0")
    assert ideas.assumptions(idea_id) == []


def test_add_assumption_unknown_idea(ideas: Ideas) -> None:
    """Unknown idea_id raises KeyError."""
    with pytest.raises(KeyError):
        ideas.add_assumption("nonexistent", "text", "low", "E0")


def test_add_assumption_killed_idea(ideas: Ideas) -> None:
    """A killed idea raises IdeaError."""
    idea_id = ideas.create("demo", "Demo")
    ideas.kill(idea_id, owner_ref="m", reason="r")
    with pytest.raises(IdeaError):
        ideas.add_assumption(idea_id, "text", "low", "E0")


def test_add_assumption_accept_risk(ideas: Ideas) -> None:
    """After accept_risk the assumption shows accepted_by_owner=True."""
    idea_id = ideas.create("demo", "Demo")
    aid = ideas.add_assumption(idea_id, "text", "low", "E0")
    ideas.accept_risk(aid, approval_id="AP-1")
    assumptions = ideas.assumptions(idea_id)
    assert assumptions[0].accepted_by_owner is True


def test_add_assumption_two_assumptions_order(ideas: Ideas) -> None:
    """Two assumptions come back in insertion order."""
    idea_id = ideas.create("demo", "Demo")
    aid1 = ideas.add_assumption(idea_id, "first", "low", "E0")
    aid2 = ideas.add_assumption(idea_id, "second", "high", "E1")
    assumptions = ideas.assumptions(idea_id)
    assert len(assumptions) == 2
    assert assumptions[0].id == aid1
    assert assumptions[1].id == aid2


def test_add_assumption_withdrawn_idea(ideas: Ideas) -> None:
    """A withdrawn idea refuses add_assumption."""
    idea_id = ideas.create("demo", "Demo")
    ideas.conn.execute("UPDATE ideas SET withdrawn = 1 WHERE id = ?", (idea_id,))
    with pytest.raises(IdeaError):
        ideas.add_assumption(idea_id, "text", "low", "E0")
