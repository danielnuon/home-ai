"""Tests for the batch_card builder in the gate's pending cards module."""

import copy
import json
from datetime import UTC, datetime
from typing import Any

from control_center.backends.gate.cards import BATCH_TITLE, batch_card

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


def test_two_rows_no_excluded() -> None:
    """Two rows, nothing excluded: correct id, title, state, batch ids, and included."""
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(id="ap_2", batch_id="bt_1")
    c = batch_card("bt_1", [r1, r2], set(), NOW)
    assert c.id == "bt_1"
    assert c.title == BATCH_TITLE.format(count=2)
    assert c.recipient is None
    assert c.state == "pending"
    assert c.batch is not None
    assert [m.id for m in c.batch] == ["ap_1", "ap_2"]
    assert all(m.included for m in c.batch)


def test_second_message_recipient_and_summary() -> None:
    """The second message's recipient is SAM and its summary is that row's rendered_card."""
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(
        id="ap_2",
        batch_id="bt_1",
        action={
            "tool": "mail.send",
            "args": {
                "draft_sha256": "a" * 64,
                "account": "icloud",
                "principal": "owner",
                "to": [SAM],
                "cc": [],
                "bcc": [],
                "subject": "Re: Friday",
                "kind": "reply",
            },
            "workspace": "personal",
            "data_class": "internal",
            "class": "R",
            "tier": "T2",
            "principal": "owner",
            "task_id": "task-1",
            "requested_by": "aitools",
        },
        rendered_card="aitools asks to run mail.send",
    )
    c = batch_card("bt_1", [r1, r2], set(), NOW)
    assert c.batch is not None
    assert c.batch[1].recipient == SAM
    assert c.batch[1].summary == "aitools asks to run mail.send"


def test_excluded_ap_2() -> None:
    """excluded={'ap_2'} unticks only ap_2."""
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(id="ap_2", batch_id="bt_1")
    c = batch_card("bt_1", [r1, r2], {"ap_2"}, NOW)
    assert c.batch is not None
    assert c.batch[0].included is True
    assert c.batch[1].included is False


def test_excluded_not_in_batch() -> None:
    """excluded={'ap_9'} (not in the batch) unticks none."""
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(id="ap_2", batch_id="bt_1")
    c = batch_card("bt_1", [r1, r2], {"ap_9"}, NOW)
    assert c.batch is not None
    assert all(m.included for m in c.batch)


def test_needs_step_up_class_c() -> None:
    """One row with class C makes needs_step_up True."""
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(id="ap_2", batch_id="bt_1", **{"class": "C"})
    c = batch_card("bt_1", [r1, r2], set(), NOW)
    assert c.needs_step_up is True


def test_needs_step_up_none() -> None:
    """None with class R does not make needs_step_up True."""
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(id="ap_2", batch_id="bt_1")
    c = batch_card("bt_1", [r1, r2], set(), NOW)
    assert c.needs_step_up is False


def test_expires_at_min() -> None:
    """Rows with 8200.0 and 7000.0 give the 7000 s time."""
    r1 = row(id="ap_1", batch_id="bt_1", expires_at=8200.0)
    r2 = row(id="ap_2", batch_id="bt_1", expires_at=7000.0)
    c = batch_card("bt_1", [r1, r2], set(), NOW)
    assert c.expires_at == datetime.fromtimestamp(7000.0, UTC)


def test_held_until_max() -> None:
    """held_until: max of non-None held_until values, or None."""
    # None and 4600.0
    r1 = row(id="ap_1", batch_id="bt_1", held_until=None)
    r2 = row(id="ap_2", batch_id="bt_1", held_until=4600.0)
    c = batch_card("bt_1", [r1, r2], set(), NOW)
    assert c.held_until == datetime.fromtimestamp(4600.0, UTC)

    # both None
    r1 = row(id="ap_1", batch_id="bt_1", held_until=None)
    r2 = row(id="ap_2", batch_id="bt_1", held_until=None)
    c = batch_card("bt_1", [r1, r2], set(), NOW)
    assert c.held_until is None

    # 4600 and 5000
    r1 = row(id="ap_1", batch_id="bt_1", held_until=4600.0)
    r2 = row(id="ap_2", batch_id="bt_1", held_until=5000.0)
    c = batch_card("bt_1", [r1, r2], set(), NOW)
    assert c.held_until == datetime.fromtimestamp(5000.0, UTC)


def test_single_row_batch() -> None:
    """A single-row batch still has title Send 1 messages and one message."""
    r1 = row(id="ap_1", batch_id="bt_1")
    c = batch_card("bt_1", [r1], set(), NOW)
    assert c.title == BATCH_TITLE.format(count=1)
    assert c.batch is not None
    assert len(c.batch) == 1


def test_excluded_not_mutated() -> None:
    """Excluded is not changed by the call (pass a set, compare after)."""
    excluded = {"ap_2"}
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(id="ap_2", batch_id="bt_1")
    batch_card("bt_1", [r1, r2], excluded, NOW)
    assert excluded == {"ap_2"}


def test_input_rows_not_mutated() -> None:
    """The input rows are not changed (compare a deep copy)."""
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(id="ap_2", batch_id="bt_1")
    original = copy.deepcopy([r1, r2])
    batch_card("bt_1", [r1, r2], set(), NOW)
    assert [r1, r2] == original
