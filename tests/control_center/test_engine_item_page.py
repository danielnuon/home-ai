"""Tests for to_item_detail in work_items (spec 7.2, decision 236)."""

from collections.abc import Mapping
from typing import Any

import pytest

from control_center.backends.engine.work_items import to_item_detail
from control_center.contract.work import WorkItemDetail


def _make_detail(**over: Any) -> Mapping[str, Any]:
    """Build a minimal detail dict, overridden by ``over``."""
    base: dict[str, Any] = {
        "id": "WI-ABC123",
        "product": "demo",
        "title": "Login",
        "risk_class": "R1",
        "state": "active",
        "stage": "D1",
        "stage_lead": "PRD-3",
        "paused": False,
        "progress": "2/11",
        "updated": "2026-12-10T12:00:00+00:00",
        "stages": [
            {
                "stage": "D0",
                "role": "GOV-3",
                "status": "done",
                "started": "t1",
                "finished": "t2",
                "evidence_path": None,
            },
            {
                "stage": "D1",
                "role": "PRD-3",
                "status": "running",
                "started": "t3",
                "finished": None,
                "evidence_path": None,
            },
        ],
        "gates": [
            {"gate": "G1", "status": "passed"},
            {"gate": "G2", "status": "not_reached"},
        ],
        "implementation_allowed": False,
        "budget_usd": 5.0,
        "spent_usd": 0.0,
    }
    return base | over


def test_default_id_and_title() -> None:
    """Default gives item.id == WI-ABC123 and item.title == Login."""
    item = to_item_detail(_make_detail())
    assert item.item.id == "WI-ABC123"
    assert item.item.title == "Login"


def test_default_history() -> None:
    """History is [(D0, Finished by GOV-3, t2), (D1, Started by PRD-3, t3)]."""
    item = to_item_detail(_make_detail())
    assert len(item.history) == 2
    assert item.history[0].code == "D0"
    assert item.history[0].text == "Finished by GOV-3"
    assert item.history[0].when == "t2"
    assert item.history[1].code == "D1"
    assert item.history[1].text == "Started by PRD-3"
    assert item.history[1].when == "t3"


def test_default_gates() -> None:
    """Gates: G1 passed, G2 waiting with Waiting for evidence."""
    item = to_item_detail(_make_detail())
    assert len(item.gates) == 2
    g1 = item.gates[0]
    assert g1.code == "G1"
    assert g1.name == "Scope and handoff"
    assert g1.state == "passed"
    assert g1.note == "Passed"
    g2 = item.gates[1]
    assert g2.code == "G2"
    assert g2.name == "Plan"
    assert g2.state == "waiting"
    assert g2.note == "Waiting for evidence"


def test_d0_not_reached_gates() -> None:
    """With stage D0 and gates G1 not_reached, G2 not_reached, G1 is waiting and G2 is todo."""
    item = to_item_detail(
        _make_detail(
            stage="D0",
            gates=[
                {"gate": "G1", "status": "not_reached"},
                {"gate": "G2", "status": "not_reached"},
            ],
        )
    )
    assert item.gates[0].state == "waiting"
    assert item.gates[0].note == "Waiting for evidence"
    assert item.gates[1].state == "todo"
    assert item.gates[1].note == ""


def test_stage_none_all_todo() -> None:
    """With stage None every not_reached gate is todo."""
    item = to_item_detail(
        _make_detail(
            stage=None,
            gates=[
                {"gate": "G1", "status": "not_reached"},
                {"gate": "G2", "status": "not_reached"},
            ],
        )
    )
    for g in item.gates:
        assert g.state == "todo"
        assert g.note == ""


def test_product_review_diff_transcripts() -> None:
    """Product and review are None, diff and transcripts are []."""
    item = to_item_detail(_make_detail())
    assert item.product is None
    assert item.review is None
    assert item.diff == []
    assert item.transcripts == []


def test_returned_stage() -> None:
    """A returned stage with finished t9 gives Returned by PRD-3 at t9."""
    item = to_item_detail(
        _make_detail(
            stages=[
                {
                    "stage": "D1",
                    "role": "PRD-3",
                    "status": "returned",
                    "started": "t3",
                    "finished": "t9",
                    "evidence_path": None,
                },
            ],
        )
    )
    assert len(item.history) == 1
    assert item.history[0].text == "Returned by PRD-3"
    assert item.history[0].when == "t9"


def test_done_stage_finished_none() -> None:
    """A done stage with finished None uses started."""
    item = to_item_detail(
        _make_detail(
            stages=[
                {
                    "stage": "D1",
                    "role": "PRD-3",
                    "status": "done",
                    "started": "t3",
                    "finished": None,
                    "evidence_path": None,
                },
            ],
        )
    )
    assert item.history[0].when == "t3"


def test_gate_failed_and_pending() -> None:
    """Gate failed gives waiting/Returned for rework; pending gives waiting/Waiting for evidence."""
    item = to_item_detail(
        _make_detail(
            gates=[
                {"gate": "G1", "status": "failed"},
                {"gate": "G2", "status": "pending"},
            ],
        )
    )
    assert item.gates[0].state == "waiting"
    assert item.gates[0].note == "Returned for rework"
    assert item.gates[1].state == "waiting"
    assert item.gates[1].note == "Waiting for evidence"


def test_empty_stages_and_gates() -> None:
    """Empty stages and gates give empty lists."""
    item = to_item_detail(
        _make_detail(
            stages=[],
            gates=[],
        )
    )
    assert item.history == []
    assert item.gates == []


def test_unknown_stage_status_raises() -> None:
    """An unknown stage status raises KeyError."""
    with pytest.raises(KeyError):
        to_item_detail(
            _make_detail(
                stages=[
                    {
                        "stage": "D1",
                        "role": "PRD-3",
                        "status": "bogus",
                        "started": "t3",
                        "finished": None,
                        "evidence_path": None,
                    },
                ],
            )
        )


def test_unknown_gate_status_raises() -> None:
    """An unknown gate status raises KeyError."""
    with pytest.raises(KeyError):
        to_item_detail(
            _make_detail(
                gates=[
                    {"gate": "G1", "status": "bogus"},
                ],
            )
        )


def test_result_is_work_item_detail() -> None:
    """The result is a WorkItemDetail."""
    item = to_item_detail(_make_detail())
    assert isinstance(item, WorkItemDetail)


def test_gate_order_preserved() -> None:
    """Three gates G1 passed, G2 failed, G3 not_reached come back in that order."""
    item = to_item_detail(
        _make_detail(
            gates=[
                {"gate": "G1", "status": "passed"},
                {"gate": "G2", "status": "failed"},
                {"gate": "G3", "status": "not_reached"},
            ],
        )
    )
    assert item.gates[0].code == "G1"
    assert item.gates[1].code == "G2"
    assert item.gates[2].code == "G3"
