"""Tests for Ideas.list_ideas."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.ideation.ideas import Ideas


@pytest.fixture
def ideas() -> Ideas:
    """An Ideas over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Ideas(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def test_empty_store_returns_empty_list(ideas: Ideas) -> None:
    """Empty store returns []."""
    result = ideas.list_ideas()
    assert result == []


def test_three_ideas_returned_newest_first(ideas: Ideas) -> None:
    """Three ideas with updated 2026-12-01, 2026-12-03, 2026-12-02 come back newest first."""
    id1 = ideas.create("demo1", "Demo 1")
    id2 = ideas.create("demo2", "Demo 2")
    id3 = ideas.create("demo3", "Demo 3")
    ideas.conn.execute("UPDATE ideas SET updated = '2026-12-01' WHERE id = ?", (id1,))
    ideas.conn.execute("UPDATE ideas SET updated = '2026-12-03' WHERE id = ?", (id2,))
    ideas.conn.execute("UPDATE ideas SET updated = '2026-12-02' WHERE id = ?", (id3,))
    result = ideas.list_ideas()
    assert [r.id for r in result] == [id2, id3, id1]


def test_equal_updated_ordered_by_id(ideas: Ideas) -> None:
    """Equal updated: ordered by id ascending."""
    id1 = ideas.create("demo1", "Demo 1")
    id2 = ideas.create("demo2", "Demo 2")
    id3 = ideas.create("demo3", "Demo 3")
    ideas.conn.execute("UPDATE ideas SET updated = '2026-12-01' WHERE id = ?", (id1,))
    ideas.conn.execute("UPDATE ideas SET updated = '2026-12-01' WHERE id = ?", (id2,))
    ideas.conn.execute("UPDATE ideas SET updated = '2026-12-01' WHERE id = ?", (id3,))
    result = ideas.list_ideas()
    ids = [r.id for r in result]
    assert ids == sorted(ids)


def test_closed_and_withdrawn_excluded_by_default(ideas: Ideas) -> None:
    """A KILLED idea, an APPROVED_FOR_DEV idea and a withdrawn idea are left out by default."""
    id1 = ideas.create("demo1", "Demo 1")
    id2 = ideas.create("demo2", "Demo 2")
    id3 = ideas.create("demo3", "Demo 3")
    ideas.conn.execute("UPDATE ideas SET state = 'KILLED' WHERE id = ?", (id1,))
    ideas.conn.execute("UPDATE ideas SET state = 'APPROVED_FOR_DEV' WHERE id = ?", (id2,))
    ideas.conn.execute("UPDATE ideas SET withdrawn = 1 WHERE id = ?", (id3,))
    result = ideas.list_ideas()
    assert result == []


def test_include_closed_returns_all(ideas: Ideas) -> None:
    """With include_closed=True all of them are returned."""
    id1 = ideas.create("demo1", "Demo 1")
    id2 = ideas.create("demo2", "Demo 2")
    id3 = ideas.create("demo3", "Demo 3")
    ideas.conn.execute("UPDATE ideas SET state = 'KILLED' WHERE id = ?", (id1,))
    ideas.conn.execute("UPDATE ideas SET state = 'APPROVED_FOR_DEV' WHERE id = ?", (id2,))
    ideas.conn.execute("UPDATE ideas SET withdrawn = 1 WHERE id = ?", (id3,))
    result = ideas.list_ideas(include_closed=True)
    assert {r.id for r in result} == {id1, id2, id3}


def test_parked_idea_returned_by_default(ideas: Ideas) -> None:
    """A PARKED idea is returned by default (parked is not closed)."""
    id1 = ideas.create("demo1", "Demo 1")
    ideas.conn.execute("UPDATE ideas SET state = 'PARKED' WHERE id = ?", (id1,))
    result = ideas.list_ideas()
    assert len(result) == 1
    assert result[0].id == id1


def test_returned_items_match_get(ideas: Ideas) -> None:
    """Returned items are Idea objects whose fields equal ideas.get(id)."""
    ideas.create("demo1", "Demo 1")
    ideas.create("demo2", "Demo 2")
    result = ideas.list_ideas()
    for r in result:
        assert r == ideas.get(r.id)
