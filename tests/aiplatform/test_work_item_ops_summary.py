"""Tests for ``work_item_ops.item_summary`` (decision 235)."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.development import lifecycle
from aiplatform.development.work_items import WorkItems
from aiplatform.pipeline_engine.work_item_ops import item_summary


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


def test_before_d0_stage_is_none(items):
    """Before D0 the stage and stage_lead are None and progress is 0/11."""
    wid = items.create("demo", "Login", "direct", "R1")
    item = items.get(wid)
    summary = item_summary(item)
    assert summary["stage"] is None
    assert summary["stage_lead"] is None
    assert summary["progress"] == "0/11"


def test_at_d2_progress_and_lead(items):
    """At D2 progress is 3/11 and stage_lead is ARC-1."""
    wid = items.create("demo", "Login", "direct", "R1")
    through(items, wid, "D2")
    item = items.get(wid)
    summary = item_summary(item)
    assert summary["progress"] == "3/11"
    assert summary["stage_lead"] == "ARC-1"


def test_r0_at_d4_progress(items):
    """An R0 item at D4 shows progress 2/4."""
    wid = items.create("demo", "Login", "direct", "R0")
    through(items, wid, "D4")
    item = items.get(wid)
    summary = item_summary(item)
    assert summary["progress"] == "2/4"


def test_done_r0_progress_and_state(items):
    """A done R0 item shows 4/4 and state done."""
    wid = items.create("demo", "Login", "direct", "R0")
    through(items, wid, "D6")
    # D6 has gate G5b; pass it to advance past D6
    items.record_gate(wid, "G5b", "passed", evidence_path=f"docs/work/{wid}/G5b.md")
    items.advance(wid)
    item = items.get(wid)
    summary = item_summary(item)
    assert summary["progress"] == "4/4"
    assert summary["state"] == "done"


def test_paused_is_bool(items):
    """The paused field is a bool."""
    wid = items.create("demo", "Login", "direct", "R1")
    item = items.get(wid)
    summary = item_summary(item)
    assert isinstance(summary["paused"], bool)


def test_summary_has_exactly_docstring_keys(items):
    """The dict has exactly the keys listed in the docstring."""
    wid = items.create("demo", "Login", "direct", "R1")
    item = items.get(wid)
    summary = item_summary(item)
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
    }
    assert set(summary.keys()) == expected_keys


def test_done_item_keeps_last_stage(items):
    """An item whose state is done keeps its last stage in stage."""
    wid = items.create("demo", "Login", "direct", "R0")
    through(items, wid, "D6")
    # D6 has gate G5b; pass it to advance past D6
    items.record_gate(wid, "G5b", "passed", evidence_path=f"docs/work/{wid}/G5b.md")
    items.advance(wid)
    item = items.get(wid)
    summary = item_summary(item)
    assert summary["stage"] == "D6"
    assert summary["state"] == "done"
