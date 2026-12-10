"""Tests for WorkItems.stage_history (spec 17.3, decision 234)."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.development import lifecycle
from aiplatform.development.work_items import WorkItems


@pytest.fixture
def items() -> WorkItems:
    """A ``WorkItems`` over an in-memory ``tasks.db`` with a fixed clock."""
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


def test_unknown_id_returns_empty_list(items: WorkItems) -> None:
    """Unknown id gives an empty list."""
    assert items.stage_history("WI-999") == []


def test_before_advance_returns_empty_list(items: WorkItems) -> None:
    """Before advance the history is empty."""
    wid = items.create("demo", "T", "direct", "R1")
    assert items.stage_history(wid) == []


def test_through_d2_stages_and_roles(items: WorkItems) -> None:
    """Through D2: stages, roles, statuses and finished values."""
    wid = items.create("demo", "T", "direct", "R1")
    through(items, wid, "D2")
    history = items.stage_history(wid)
    assert len(history) == 3
    assert [r["stage"] for r in history] == ["D0", "D1", "D2"]
    assert [r["role"] for r in history] == ["GOV-3", "PRD-3", "ARC-1"]
    assert [r["status"] for r in history] == ["done", "done", "running"]
    assert history[0]["finished"] is not None
    assert history[1]["finished"] is not None
    assert history[2]["finished"] is None


def test_history_dict_keys(items: WorkItems) -> None:
    """Each dict has exactly the keys stage, role, status, started, finished, evidence_path."""
    wid = items.create("demo", "T", "direct", "R1")
    through(items, wid, "D2")
    history = items.stage_history(wid)
    expected_keys = {"stage", "role", "status", "started", "finished", "evidence_path"}
    for row in history:
        assert set(row.keys()) == expected_keys


def test_return_to_marks_d4_returned_and_starts_new_d2(items: WorkItems) -> None:
    """After return_to D2, the D4 row is returned and the last row is a new running D2."""
    wid = items.create("demo", "T", "direct", "R1")
    through(items, wid, "D4")
    items.return_to(wid, "D2", evidence_path=f"docs/work/{wid}/dcr.md")
    history = items.stage_history(wid)
    statuses = [r["status"] for r in history]
    assert "returned" in statuses
    assert history[-1]["stage"] == "D2"
    assert history[-1]["status"] == "running"


def test_another_items_stages_not_in_history(items: WorkItems) -> None:
    """Another item's stages never appear in this item's history."""
    wid1 = items.create("demo", "T", "direct", "R1")
    wid2 = items.create("demo", "T", "direct", "R1")
    through(items, wid1, "D2")
    through(items, wid2, "D2")
    history1 = items.stage_history(wid1)
    assert len(history1) == 3
    for row in history1:
        assert row["stage"] in ("D0", "D1", "D2")
