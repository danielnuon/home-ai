"""Tests for ``work_item_ops.item_detail`` (decision 235)."""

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


def test_unknown_id_raises_keyerror(items):
    """An unknown work item id raises KeyError."""
    with pytest.raises(KeyError):
        item_detail(items, "nonexistent-id")


def test_r1_at_d4_gates_and_allowed(items):
    """R1 at D4: 9 gates, G1-G4 passed, rest not_reached, allowed True."""
    wid = items.create("demo", "Login", "direct", "R1")
    through(items, wid, "D4")
    detail = item_detail(items, wid)
    gates = detail["gates"]
    assert len(gates) == 9
    expected_gates = ["G1", "G2", "G3", "G4", "G5a", "G5b", "G6", "G7", "G8"]
    for i, g in enumerate(expected_gates):
        assert gates[i]["gate"] == g
    for g in gates[:4]:
        assert g["status"] == "passed"
    for g in gates[4:]:
        assert g["status"] == "not_reached"
    assert detail["implementation_allowed"] is True


def test_r0_lists_only_g1_g5a_g5b(items):
    """An R0 item lists only G1, G5a, G5b."""
    wid = items.create("demo", "Login", "direct", "R0")
    through(items, wid, "D4")
    detail = item_detail(items, wid)
    gates = detail["gates"]
    assert len(gates) == 3
    assert gates[0]["gate"] == "G1"
    assert gates[1]["gate"] == "G5a"
    assert gates[2]["gate"] == "G5b"


def test_stages_equals_stage_history(items):
    """Stages equals items.stage_history(id)."""
    wid = items.create("demo", "Login", "direct", "R1")
    through(items, wid, "D2")
    detail = item_detail(items, wid)
    assert detail["stages"] == items.stage_history(wid)
