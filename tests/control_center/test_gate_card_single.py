"""Tests for the card() builder in the gate's pending cards module."""

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from control_center.backends.gate.cards import FALLBACK_EMPLOYEE, card

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
PAT, SAM, KIM = "pat@example.org", "sam@example.org", "kim@example.org"


def row(action: dict[str, Any] | None = None, **columns: Any) -> dict[str, Any]:
    """A pending row as the gate's `pending` op returns it: a T2 reply to Pat by default."""
    base_action = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": [PAT],
            "cc": [],
            "bcc": [],
            "subject": "Re: Thursday",
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T2",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    base = {
        "id": "ap_1",
        "class": "R",
        "data_class": "internal",
        "principal": "owner",
        "task_id": "task-1",
        "action_json": json.dumps(action or base_action),
        "action_sha256": "b" * 64,
        "requested_by": "aitools",
        "rendered_card": "aitools asks to run mail.send",
        "status": "pending",
        "requested_at": 1000.0,
        "expires_at": 8200.0,
        "held_until": None,
        "batch_id": None,
    }
    return base | columns


def test_default_row() -> None:
    """Default row produces the expected card fields."""
    c = card(row(), NOW)
    assert c.id == "ap_1"
    assert c.title == "Send an email"
    assert c.employee_name == FALLBACK_EMPLOYEE
    assert c.department == "personal"
    assert c.domain == "personal"
    assert c.tier == "T2"
    assert c.recipient == PAT
    assert c.summary == "aitools asks to run mail.send"
    assert c.draft is None
    assert c.state == "pending"
    assert c.needs_step_up is False
    assert c.principal == "owner"


def test_expires_at_and_held_until() -> None:
    """expires_at is 8200s from epoch; held_until=4600 gives 01:16:40."""
    c = card(row(), NOW)
    assert c.expires_at == datetime(1970, 1, 1, 2, 16, 40, tzinfo=UTC)
    assert c.held_until is None
    c2 = card(row(held_until=4600.0), NOW)
    assert c2.held_until == datetime(1970, 1, 1, 1, 16, 40, tzinfo=UTC)


def test_recipient_multiple_to() -> None:
    """to: [PAT, SAM, KIM] gives 'pat@example.org and 2 more'."""
    act = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": [PAT, SAM, KIM],
            "cc": [],
            "bcc": [],
            "subject": "Re: Thursday",
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T2",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    c = card(row(action=act), NOW)
    assert c.recipient == "pat@example.org and 2 more"


def test_recipient_to_cc() -> None:
    """to: [PAT], cc: [SAM] gives 'pat@example.org and 1 more'."""
    act = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": [PAT],
            "cc": [SAM],
            "bcc": [],
            "subject": "Re: Thursday",
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T2",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    c = card(row(action=act), NOW)
    assert c.recipient == "pat@example.org and 1 more"


def test_recipient_non_normalized() -> None:
    """A non-normalized address gives recipient None (no exception)."""
    act = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": ["Pat@Example.org"],
            "cc": [],
            "bcc": [],
            "subject": "Re: Thursday",
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T2",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    c = card(row(action=act), NOW)
    assert c.recipient is None


def test_non_send_tool() -> None:
    """A non-send tool gives title 'Run repo.push', department 'engineering', recipient None."""
    act = {
        "tool": "repo.push",
        "args": {},
        "workspace": "engineering",
        "data_class": "internal",
        "class": "R",
        "tier": "T2",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    c = card(row(action=act), NOW)
    assert c.title == "Run repo.push"
    assert c.department == "engineering"
    assert c.recipient is None


@pytest.mark.parametrize(
    "tool,expected_title",
    [
        ("calendar.invite", "Send a calendar invite"),
        ("messages.send", "Send a text message"),
    ],
)
def test_send_tool_titles(tool: str, expected_title: str) -> None:
    """calendar.invite and messages.send titles come from the constant."""
    act = {
        "tool": tool,
        "args": {},
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T2",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    c = card(row(action=act), NOW)
    assert c.title == expected_title
    assert c.recipient is None


def test_role_employee_name() -> None:
    """role: 'Chrono' gives employee 'Chrono'; role: '' and role: 5 give FALLBACK_EMPLOYEE."""
    act1 = {"role": "Chrono"}
    act1["tool"] = "mail.send"
    act1["args"] = {
        "draft_sha256": "a" * 64,
        "account": "icloud",
        "principal": "owner",
        "to": [PAT],
        "cc": [],
        "bcc": [],
        "subject": "Re: Thursday",
        "kind": "reply",
    }
    act1["workspace"] = "personal"
    act1["data_class"] = "internal"
    act1["class"] = "R"
    act1["tier"] = "T2"
    act1["principal"] = "owner"
    act1["task_id"] = "task-1"
    act1["requested_by"] = "aitools"
    c1 = card(row(action=act1), NOW)
    assert c1.employee_name == "Chrono"
    act2 = {"role": ""}
    act2["tool"] = "mail.send"
    act2["args"] = {
        "draft_sha256": "a" * 64,
        "account": "icloud",
        "principal": "owner",
        "to": [PAT],
        "cc": [],
        "bcc": [],
        "subject": "Re: Thursday",
        "kind": "reply",
    }
    act2["workspace"] = "personal"
    act2["data_class"] = "internal"
    act2["class"] = "R"
    act2["tier"] = "T2"
    act2["principal"] = "owner"
    act2["task_id"] = "task-1"
    act2["requested_by"] = "aitools"
    c2 = card(row(action=act2), NOW)
    assert c2.employee_name == FALLBACK_EMPLOYEE
    act3 = {"role": 5}
    act3["tool"] = "mail.send"
    act3["args"] = {
        "draft_sha256": "a" * 64,
        "account": "icloud",
        "principal": "owner",
        "to": [PAT],
        "cc": [],
        "bcc": [],
        "subject": "Re: Thursday",
        "kind": "reply",
    }
    act3["workspace"] = "personal"
    act3["data_class"] = "internal"
    act3["class"] = "R"
    act3["tier"] = "T2"
    act3["principal"] = "owner"
    act3["task_id"] = "task-1"
    act3["requested_by"] = "aitools"
    c3 = card(row(action=act3), NOW)
    assert c3.employee_name == FALLBACK_EMPLOYEE


def test_needs_step_up_class_c() -> None:
    """Class 'C' gives needs_step_up True."""
    c = card(row(**{"class": "C"}), NOW)
    assert c.needs_step_up is True


def test_needs_step_up_data_class_restricted() -> None:
    """data_class 'restricted' gives needs_step_up True."""
    c = card(row(data_class="restricted"), NOW)
    assert c.needs_step_up is True


def test_needs_step_up_class_p_internal() -> None:
    """Class 'P' with data_class 'internal' gives needs_step_up False."""
    c = card(row(**{"class": "P"}, data_class="internal"), NOW)
    assert c.needs_step_up is False


def test_tier_t1_or_missing() -> None:
    """Tier 'T1' or missing gives None."""
    act1 = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": [PAT],
            "cc": [],
            "bcc": [],
            "subject": "Re: Thursday",
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T1",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    c1 = card(row(action=act1), NOW)
    assert c1.tier is None
    act2 = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": [PAT],
            "cc": [],
            "bcc": [],
            "subject": "Re: Thursday",
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    c2 = card(row(action=act2), NOW)
    assert c2.tier is None


def test_tier_t3() -> None:
    """Tier 'T3' gives 'T3'."""
    act = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": [PAT],
            "cc": [],
            "bcc": [],
            "subject": "Re: Thursday",
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T3",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    c = card(row(action=act), NOW)
    assert c.tier == "T3"


def test_principal_none() -> None:
    """principal=None in the row gives principal ''."""
    c = card(row(principal=None), NOW)
    assert c.principal == ""
