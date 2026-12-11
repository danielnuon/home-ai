"""Tests for to_work_item in work_items.py."""

from collections.abc import Mapping
from typing import Any

from control_center.backends.engine.work_items import to_work_item
from control_center.contract.work import WorkItem


def _summary(**over: Any) -> Mapping[str, Any]:
    """An item_summary dict, overridden by ``over``."""
    base: dict[str, Any] = {
        "id": "WI-ABC123",
        "product": "demo",
        "title": "Login",
        "risk_class": "R1",
        "state": "active",
        "stage": "D2",
        "stage_lead": "ARC-1",
        "paused": False,
        "progress": "3/11",
        "updated": "2026-12-10T12:00:00+00:00",
    }
    return base | over


def test_default_maps_to_in_progress():
    """Default summary maps to status in_progress / In progress."""
    result = to_work_item(_summary())
    assert result.status.status == "in_progress"
    assert result.status.label == "In progress"


def test_default_progress():
    """Default progress 3/11 maps to 0.27."""
    result = to_work_item(_summary())
    assert result.progress == 0.27


def test_default_now_and_employee_name():
    """Default now is 'D2 ARC-1' and employee_name is 'ARC-1'."""
    result = to_work_item(_summary())
    assert result.now == "D2 ARC-1"
    assert result.employee_name == "ARC-1"


def test_default_department_eta_cost_product():
    """Default department is engineering, eta is '', cost is 0.0, product_id is demo."""
    result = to_work_item(_summary())
    assert result.department == "engineering"
    assert result.eta == ""
    assert result.cost_usd == 0.0
    assert result.product_id == "demo"


def test_paused_active_attention():
    """Paused active maps to attention / Paused and employee_state waiting."""
    result = to_work_item(_summary(paused=True))
    assert result.status.status == "attention"
    assert result.status.label == "Paused"
    assert result.employee_state == "waiting"


def test_blocked_problem():
    """Blocked state maps to problem and employee_state blocked."""
    result = to_work_item(_summary(state="blocked"))
    assert result.status.status == "problem"
    assert result.status.label == "Blocked"
    assert result.employee_state == "blocked"


def test_done_r0_progress_1_0():
    """Done R0 with progress 4/4 maps to 1.0."""
    result = to_work_item(_summary(state="done", risk_class="R0", progress="4/4"))
    assert result.progress == 1.0


def test_before_d0():
    """Before D0 (stage None, stage_lead None, progress 0/11) gives empty now and employee_name."""
    result = to_work_item(_summary(stage=None, stage_lead=None, progress="0/11"))
    assert result.now == ""
    assert result.employee_name == ""


def test_waiting_on_owner_active_at_d0():
    """waiting_on_owner is True only for active item at D0."""
    assert to_work_item(_summary(stage="D0", stage_lead="PM-1")).waiting_on_owner is True
    assert to_work_item(_summary(stage="D0", state="blocked")).waiting_on_owner is False
    assert to_work_item(_summary(stage="D0", state="cancelled")).waiting_on_owner is False
    assert to_work_item(_summary()).waiting_on_owner is False
    assert to_work_item(_summary(stage=None, stage_lead=None)).waiting_on_owner is False


def test_progress_edge_cases():
    """Progress 0/4 -> 0.0 and 2/3 -> 0.67."""
    result1 = to_work_item(_summary(progress="0/4"))
    assert result1.progress == 0.0
    result2 = to_work_item(_summary(progress="2/3"))
    assert result2.progress == 0.67


def test_result_validates_as_work_item():
    """The result is a valid WorkItem instance."""
    result = to_work_item(_summary())
    assert isinstance(result, WorkItem)
