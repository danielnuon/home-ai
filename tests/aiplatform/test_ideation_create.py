"""Tests for Ideas.create."""

import re
import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.ideation.ideas import IdeaError, Ideas


@pytest.fixture
def ideas() -> Ideas:
    """An Ideas over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Ideas(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def test_create_returns_id_and_get(ideas: Ideas) -> None:
    """Basic create returns an id and get returns the expected idea."""
    idea_id = ideas.create("meal-plan", "  Meal planner  ", "  plan meals ")
    assert re.match(r"^IDEA-[0-9A-F]{6}$", idea_id)
    idea = ideas.get(idea_id)
    assert idea.title == "Meal planner"
    assert idea.summary == "plan meals"
    assert idea.state == "CAPTURED"
    assert idea.data_class == "restricted"
    assert idea.cloud is False
    assert idea.paused is False
    assert idea.withdrawn is False
    assert idea.readiness is None
    assert idea.created == "2026-12-10T12:00:00+00:00"
    assert idea.updated == "2026-12-10T12:00:00+00:00"


def test_create_writes_one_event(ideas: Ideas) -> None:
    """Exactly one idea_events row for a create with capture action."""
    idea_id = ideas.create("meal-plan", "Meal planner", "plan meals")
    rows = ideas.conn.execute(
        "SELECT action, from_state, to_state FROM idea_events WHERE idea_id = ?",
        (idea_id,),
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["action"] == "capture"
    assert rows[0]["from_state"] is None
    assert rows[0]["to_state"] == "CAPTURED"


def test_create_thread_id_defaults_to_none(ideas: Ideas) -> None:
    """thread_id defaults to None and is stored as NULL."""
    idea_id = ideas.create("meal-plan", "Meal planner", "plan meals")
    row = ideas.conn.execute("SELECT thread_id FROM ideas WHERE id = ?", (idea_id,)).fetchone()
    assert row["thread_id"] is None


def test_create_duplicate_slug_raises(ideas: Ideas) -> None:
    """A second create with the same slug raises IdeaError; still one row in ideas."""
    ideas.create("meal-plan", "Meal planner", "plan meals")
    with pytest.raises(IdeaError):
        ideas.create("meal-plan", "Another", "other")
    count = ideas.conn.execute("SELECT count(*) FROM ideas").fetchone()[0]
    assert count == 1


def test_create_invalid_slugs(ideas: Ideas) -> None:
    """Invalid slugs each raise IdeaError and nothing is written."""
    for slug in ["", "Meal", "-x", "a/b", "a..b/", "x" * 64]:
        with pytest.raises(IdeaError):
            ideas.create(slug, "Title", "Summary")
    assert ideas.conn.execute("SELECT count(*) FROM ideas").fetchone()[0] == 0
    assert ideas.conn.execute("SELECT count(*) FROM idea_events").fetchone()[0] == 0


def test_create_blank_title_raises(ideas: Ideas) -> None:
    """Title of only spaces raises IdeaError; nothing written."""
    with pytest.raises(IdeaError):
        ideas.create("meal-plan", "   ", "Summary")
    assert ideas.conn.execute("SELECT count(*) FROM ideas").fetchone()[0] == 0
    assert ideas.conn.execute("SELECT count(*) FROM idea_events").fetchone()[0] == 0


def test_create_different_slugs_different_ids(ideas: Ideas) -> None:
    """Two creates with different slugs give different ids."""
    id1 = ideas.create("slug-one", "Title One", "Summary one")
    id2 = ideas.create("slug-two", "Title Two", "Summary two")
    assert id1 != id2


def test_create_then_confirm(ideas: Ideas) -> None:
    """After create, confirm works and confirmed returns True."""
    idea_id = ideas.create("meal-plan", "Meal planner", "plan meals")
    ideas.confirm(idea_id, "owner")
    assert ideas.confirmed(idea_id) is True


def test_create_slug_63_chars_accepted(ideas: Ideas) -> None:
    """Slug of exactly 63 characters is accepted."""
    idea_id = ideas.create("a" * 63, "Title", "Summary")
    assert re.match(r"^IDEA-[0-9A-F]{6}$", idea_id)
    idea = ideas.get(idea_id)
    assert idea.slug == "a" * 63


def test_create_summary_only_spaces_stored_empty(ideas: Ideas) -> None:
    """A summary of only spaces is stored as empty string."""
    idea_id = ideas.create("meal-plan", "Title", "   ")
    idea = ideas.get(idea_id)
    assert idea.summary == ""
