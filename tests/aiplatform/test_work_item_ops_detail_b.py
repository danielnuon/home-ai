"""Edge-case tests for ``work_item_ops.item_detail`` (decision 235)."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.development import lifecycle
from aiplatform.development.work_items import WorkItems
from aiplatform.pipeline_engine.work_item_ops import item_detail


@pytest.fixture
def items() -> WorkItems:
    """A WorkItems over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return WorkItems(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def through(items, wid, until):
    """Advance wid, passing each gate, until stage `until` is running."""
    stage = items.advance(wid)
    while stage != until:
        gate = lifecycle.GATE_AFTER.get(stage or "")
        if gate:
            items.record_gate(wid, gate, "passed", evidence_path=f"docs/work/{wid}/{gate}.md")
        stage = items.advance(wid)


def test_failed_gate_shows_failed(items):
    """A failed gate shows status 'failed' in the gates list."""
    wid = items.create("demo", "Login", "direct", "R1")
    through(items, wid, "D2")
    items.record_gate(wid, "G3", "failed", evidence_path=f"docs/work/{wid}/G3.md")
    detail = item_detail(items, wid)
    gate_statuses = {g["gate"]: g["status"] for g in detail["gates"]}
    assert gate_statuses["G3"] == "failed"


def test_return_to_resets_later_gates(items):
    """After return_to D4->D2: G4 pending, G3 failed, implementation_allowed False."""
    wid = items.create("demo", "Login", "direct", "R1")
    through(items, wid, "D3")
    items.record_gate(wid, "G4", "passed", evidence_path=f"docs/work/{wid}/G4.md")
    items.advance(wid)
    items.return_to(wid, "D2", evidence_path=f"docs/work/{wid}/dcr.md")
    detail = item_detail(items, wid)
    gate_statuses = {g["gate"]: g["status"] for g in detail["gates"]}
    assert gate_statuses["G4"] == "pending"
    assert gate_statuses["G3"] == "failed"
    assert detail["implementation_allowed"] is False


def test_budget_and_spent_match_item(items):
    """budget_usd and spent_usd in detail match the item's values."""
    wid = items.create("demo", "Login", "direct", "R1")
    item = items.get(wid)
    detail = item_detail(items, wid)
    assert detail["budget_usd"] == item.budget_usd
    assert detail["spent_usd"] == item.spent_usd


def test_detail_has_all_summary_keys(items):
    """Every item_summary key is present in the detail dict."""
    wid = items.create("demo", "Login", "direct", "R1")
    detail = item_detail(items, wid)
    expected_keys = {
        "id",
        "product",
        "title",
        "risk_class",
        "state",
        "stage",
        "stage_lead",
        "paused",
        "progress",
        "updated",
        "stages",
        "gates",
        "implementation_allowed",
        "budget_usd",
        "spent_usd",
    }
    assert set(detail.keys()) == expected_keys


def test_paused_item_not_allowed_to_implement(items):
    """A paused item is not allowed to implement."""
    wid = items.create("demo", "Login", "direct", "R1")
    through(items, wid, "D3")
    items.record_gate(wid, "G4", "passed", evidence_path=f"docs/work/{wid}/G4.md")
    items.advance(wid)
    items.set_paused(wid, paused=True)
    detail = item_detail(items, wid)
    assert detail["implementation_allowed"] is False
