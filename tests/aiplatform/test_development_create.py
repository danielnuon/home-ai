"""Tests for WorkItems.create."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.development import lifecycle
from aiplatform.development.work_items import WorkItems


@pytest.fixture
def items() -> WorkItems:
    """A WorkItems over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return WorkItems(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def test_create_returns_valid_id_and_stores_data(items: WorkItems) -> None:
    """Basic create returns a valid id and get shows correct data."""
    id_ = items.create("demo", "  Add login  ", "direct", "R1")
    assert id_ is not None
    import re

    assert re.match(r"^WI-[0-9A-F]{6}$", id_)
    item = items.get(id_)
    assert item.title == "Add login"
    assert item.state == "active"
    assert item.current_stage is None
    assert item.paused is False
    assert item.spent_usd == 0
    assert item.created == "2026-12-10T12:00:00+00:00"
    assert item.updated == "2026-12-10T12:00:00+00:00"


def test_create_no_rows_in_stages_or_gates(items: WorkItems) -> None:
    """After create there are no rows in stages or gates tables."""
    items.create("demo", "Add login", "direct", "R1")
    stages_count = items.conn.execute("SELECT count(*) FROM stages").fetchone()[0]
    gates_count = items.conn.execute("SELECT count(*) FROM gates").fetchone()[0]
    assert stages_count == 0
    assert gates_count == 0


def test_create_with_budget_stores_budget(items: WorkItems) -> None:
    """Budget of 2.5 is stored correctly."""
    id_ = items.create("demo", "Add login", "direct", "R1", budget_usd=2.5)
    item = items.get(id_)
    assert item.budget_usd == 2.5


def test_create_empty_product_raises_value_error(items: WorkItems) -> None:
    """Empty product raises ValueError and nothing is written."""
    with pytest.raises(ValueError):
        items.create("", "Add login", "direct", "R1")
    count = items.conn.execute("SELECT count(*) FROM work_items").fetchone()[0]
    assert count == 0


def test_create_whitespace_title_raises_value_error(items: WorkItems) -> None:
    """Whitespace-only title raises ValueError and nothing is written."""
    with pytest.raises(ValueError):
        items.create("demo", "   ", "direct", "R1")
    count = items.conn.execute("SELECT count(*) FROM work_items").fetchone()[0]
    assert count == 0


def test_create_unknown_origin_raises_value_error(items: WorkItems) -> None:
    """Unknown origin raises ValueError and nothing is written."""
    with pytest.raises(ValueError):
        items.create("demo", "Add login", "email", "R1")
    count = items.conn.execute("SELECT count(*) FROM work_items").fetchone()[0]
    assert count == 0


def test_create_negative_budget_raises_value_error(items: WorkItems) -> None:
    """Negative budget raises ValueError and nothing is written."""
    with pytest.raises(ValueError):
        items.create("demo", "Add login", "direct", "R1", budget_usd=-0.01)
    count = items.conn.execute("SELECT count(*) FROM work_items").fetchone()[0]
    assert count == 0


def test_create_r2_raises_risk_class_error(items: WorkItems) -> None:
    """R2 raises RiskClassError and nothing is written."""
    with pytest.raises(lifecycle.RiskClassError):
        items.create("demo", "Add login", "direct", "R2")
    count = items.conn.execute("SELECT count(*) FROM work_items").fetchone()[0]
    assert count == 0


def test_create_r3_raises_risk_class_error(items: WorkItems) -> None:
    """R3 raises RiskClassError and nothing is written."""
    with pytest.raises(lifecycle.RiskClassError):
        items.create("demo", "Add login", "direct", "R3")
    count = items.conn.execute("SELECT count(*) FROM work_items").fetchone()[0]
    assert count == 0


def test_create_r9_raises_risk_class_error(items: WorkItems) -> None:
    """R9 raises RiskClassError and nothing is written."""
    with pytest.raises(lifecycle.RiskClassError):
        items.create("demo", "Add login", "direct", "R9")
    count = items.conn.execute("SELECT count(*) FROM work_items").fetchone()[0]
    assert count == 0


def test_two_creates_give_different_ids(items: WorkItems) -> None:
    """Two creates produce two different ids."""
    id1 = items.create("demo", "Add login", "direct", "R1")
    id2 = items.create("demo", "Add login", "direct", "R1")
    assert id1 != id2


def test_create_with_r0_then_advance_returns_d0(items: WorkItems) -> None:
    """Create with R0 then advance returns D0."""
    id_ = items.create("demo", "Add login", "direct", "R0")
    stage = items.advance(id_)
    assert stage == "D0"
