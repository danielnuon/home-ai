"""Tests for item_summary in work_item_ops.

Phase 11, decision 235.
"""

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


class TestItemSummaryBeforeD0:
    """Tests for an item that has not yet advanced past creation."""

    def test_stage_is_none_before_d0(self, items):
        """Before D0 the stage key is None."""
        wid = items.create("demo", "Login", "direct", "R1")
        summary = item_summary(items, wid)
        assert summary["stage"] is None

    def test_stage_lead_is_none_before_d0(self, items):
        """Before D0 the stage_lead key is None."""
        wid = items.create("demo", "Login", "direct", "R1")
        summary = item_summary(items, wid)
        assert summary["stage_lead"] is None

    def test_progress_is_0_11_before_d0(self, items):
        """Before D0 the progress is 0/11 for an R1 item."""
        wid = items.create("demo", "Login", "direct", "R1")
        summary = item_summary(items, wid)
        assert summary["progress"] == "0/11"


class TestItemSummaryAtD2:
    """Tests for an item that has advanced to D2."""

    def test_progress_at_d2(self, items):
        """At D2 the progress is 3/11 for an R1 item."""
        wid = items.create("demo", "Login", "direct", "R1")
        through(items, wid, "D2")
        summary = item_summary(items, wid)
        assert summary["progress"] == "3/11"

    def test_stage_lead_at_d2(self, items):
        """At D2 the stage_lead is ARC-1 for an R1 item."""
        wid = items.create("demo", "Login", "direct", "R1")
        through(items, wid, "D2")
        summary = item_summary(items, wid)
        assert summary["stage_lead"] == "ARC-1"


class TestItemSummaryR0:
    """Tests for an R0 work item."""

    def test_r0_at_d4_progress(self, items):
        """An R0 item at D4 shows 2/4 progress."""
        wid = items.create("demo", "Login", "direct", "R0")
        through(items, wid, "D4")
        summary = item_summary(items, wid)
        assert summary["progress"] == "2/4"

    def test_done_r0_progress_and_state(self, items):
        """A done R0 item shows 4/4 and state done."""
        wid = items.create("demo", "Login", "direct", "R0")
        through(items, wid, "D6")
        items.record_gate(wid, "G5b", "passed", evidence_path=f"docs/work/{wid}/G5b.md")
        items.advance(wid)
        summary = item_summary(items, wid)
        assert summary["progress"] == "4/4"
        assert summary["state"] == "done"


class TestItemSummaryPaused:
    """Tests for the paused field."""

    def test_paused_is_bool(self, items):
        """The paused key is a bool."""
        wid = items.create("demo", "Login", "direct", "R1")
        summary = item_summary(items, wid)
        assert isinstance(summary["paused"], bool)


class TestItemSummaryKeys:
    """Tests for the exact keys in the summary dict."""

    def test_dict_has_exactly_docstring_keys(self, items):
        """The dict has exactly the docstring's keys."""
        wid = items.create("demo", "Login", "direct", "R1")
        summary = item_summary(items, wid)
        expected_keys = {"stage", "stage_lead", "progress", "paused", "state"}
        assert set(summary.keys()) == expected_keys


class TestItemSummaryDoneKeepsStage:
    """Edge case: a done item keeps its last stage."""

    def test_done_item_keeps_last_stage(self, items):
        """An item whose state is done keeps its last stage in stage."""
        wid = items.create("demo", "Login", "direct", "R0")
        through(items, wid, "D6")
        items.record_gate(wid, "G5b", "passed", evidence_path=f"docs/work/{wid}/G5b.md")
        items.advance(wid)
        summary = item_summary(items, wid)
        assert summary["stage"] == "D6"
