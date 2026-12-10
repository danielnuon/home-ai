"""Tests for WorkItems.list_items (spec 17.3, 22)."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.development.work_items import WorkItems


@pytest.fixture
def items() -> WorkItems:
    """A ``WorkItems`` over an in-memory ``tasks.db`` with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return WorkItems(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def row(items, wid, product="demo", state="active", updated="2026-12-01T00:00:00+00:00"):
    """Insert a work_items row directly."""
    items.conn.execute(
        "INSERT INTO work_items (id, product, title, origin, risk_class, state, created, updated) "
        "VALUES (?, ?, 'T', 'direct', 'R1', ?, ?, ?)",
        (wid, product, state, updated, updated),
    )


def test_empty_store(items):
    """Empty store returns []."""
    assert items.list_items() == []


def test_order_newest_first(items):
    """Newest updated first; equal updated sorted by id ascending."""
    row(items, "a", updated="2026-12-01T00:00:00+00:00")
    row(items, "b", updated="2026-12-02T00:00:00+00:00")
    row(items, "c", updated="2026-12-01T00:00:00+00:00")
    result = items.list_items()
    assert [r.id for r in result] == ["b", "a", "c"]


def test_done_cancelled_excluded_by_default(items):
    """Done and cancelled rows are left out by default; blocked rows are included."""
    row(items, "a", state="blocked")
    row(items, "b", state="done")
    row(items, "c", state="cancelled")
    result = items.list_items()
    assert [r.id for r in result] == ["a"]


def test_include_closed_includes_done_cancelled(items):
    """include_closed=True includes done and cancelled items."""
    row(items, "a", state="blocked", updated="2026-12-01T00:00:00+00:00")
    row(items, "b", state="done", updated="2026-12-02T00:00:00+00:00")
    row(items, "c", state="cancelled", updated="2026-12-03T00:00:00+00:00")
    result = items.list_items(include_closed=True)
    assert [r.id for r in result] == ["c", "b", "a"]


def test_product_filter_combined_with_include_closed(items):
    """product='a' returns only product a's rows; combined with include_closed."""
    row(items, "a1", product="a", state="active", updated="2026-12-01T00:00:00+00:00")
    row(items, "a2", product="a", state="done", updated="2026-12-02T00:00:00+00:00")
    row(items, "b1", product="b", state="active")
    result = items.list_items(product="a", include_closed=True)
    assert [r.id for r in result] == ["a2", "a1"]


def test_paused_is_bool(items):
    """Paused comes back as a bool (set with UPDATE work_items SET paused = 1)."""
    row(items, "a")
    items.conn.execute("UPDATE work_items SET paused = 1 WHERE id = 'a'")
    result = items.list_items()
    assert result[0].paused is True
