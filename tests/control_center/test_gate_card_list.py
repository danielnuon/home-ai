"""Tests for the cards builder in the gate's pending cards module."""

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from control_center.backends.gate.cards import cards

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


def test_no_rows() -> None:
    """No rows gives an empty list."""
    result = cards([], {}, NOW)
    assert result == []


def test_three_single_rows() -> None:
    """Three single rows give three cards with those ids in that order."""
    r1 = row(id="ap_1", batch_id=None)
    r2 = row(id="ap_2", batch_id=None)
    r3 = row(id="ap_3", batch_id=None)
    result = cards([r1, r2, r3], {}, NOW)
    assert len(result) == 3
    assert result[0].id == "ap_1"
    assert result[1].id == "ap_2"
    assert result[2].id == "ap_3"


def test_mixed_single_and_batch() -> None:
    """ap_1 single, ap_2/ap_3 batch bt_1, ap_4 single gives ids [ap_1, bt_1, ap_4]."""
    r1 = row(id="ap_1", batch_id=None)
    r2 = row(id="ap_2", batch_id="bt_1")
    r3 = row(id="ap_3", batch_id="bt_1")
    r4 = row(id="ap_4", batch_id=None)
    result = cards([r1, r2, r3, r4], {}, NOW)
    assert len(result) == 3
    assert result[0].id == "ap_1"
    assert result[1].id == "bt_1"
    assert result[2].id == "ap_4"
    assert result[1].batch is not None
    assert [m.id for m in result[1].batch] == ["ap_2", "ap_3"]


def test_interleaved_batches() -> None:
    """Interleaved batches: bt_1, bt_2, bt_1, bt_2 gives [bt_1, bt_2] with correct messages."""
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(id="ap_2", batch_id="bt_2")
    r3 = row(id="ap_3", batch_id="bt_1")
    r4 = row(id="ap_4", batch_id="bt_2")
    result = cards([r1, r2, r3, r4], {}, NOW)
    assert len(result) == 2
    assert result[0].id == "bt_1"
    assert result[1].id == "bt_2"
    assert [m.id for m in result[0].batch] == ["ap_1", "ap_3"]
    assert [m.id for m in result[1].batch] == ["ap_2", "ap_4"]


def test_excluded_unticks_batch_item() -> None:
    """excluded={"bt_1": {"ap_3"}} unticks ap_3 only; other batch items stay ticked."""
    r1 = row(id="ap_1", batch_id="bt_1")
    r2 = row(id="ap_2", batch_id="bt_1")
    r3 = row(id="ap_3", batch_id="bt_1")
    excluded = {"bt_1": {"ap_3"}}
    result = cards([r1, r2, r3], excluded, NOW)
    assert len(result) == 1
    assert result[0].id == "bt_1"
    assert result[0].batch is not None
    msgs = {m.id: m.included for m in result[0].batch}
    assert msgs["ap_1"] is True
    assert msgs["ap_2"] is True
    assert msgs["ap_3"] is False


def test_excluded_for_single_card_changes_nothing() -> None:
    """An excluded entry for a single card's id changes nothing."""
    r1 = row(id="ap_1", batch_id=None)
    excluded = {"ap_1": set()}
    result = cards([r1], excluded, NOW)
    assert len(result) == 1
    assert result[0].id == "ap_1"


def test_single_row_batch() -> None:
    """A batch with one pending row still becomes a batch card."""
    r1 = row(id="ap_1", batch_id="bt_1")
    result = cards([r1], {}, NOW)
    assert len(result) == 1
    assert result[0].id == "bt_1"
    assert result[0].batch is not None
    assert len(result[0].batch) == 1


@pytest.mark.parametrize(
    "rows,expected_count",
    [
        pytest.param(
            [
                row(id="ap_1", batch_id=None),
                row(id="ap_2", batch_id=None),
                row(id="ap_3", batch_id=None),
            ],
            3,
            id="all_single",
        ),
        pytest.param(
            [
                row(id="ap_1", batch_id="bt_1"),
                row(id="ap_2", batch_id="bt_1"),
                row(id="ap_3", batch_id="bt_2"),
                row(id="ap_4", batch_id="bt_2"),
            ],
            2,
            id="all_batch",
        ),
    ],
)
def test_card_count_equals_singles_plus_distinct_batches(
    rows: list[dict[str, Any]], expected_count: int
) -> None:
    """The number of cards equals singles plus distinct batch ids (parametrize two layouts)."""
    result = cards(rows, {}, NOW)
    assert len(result) == expected_count
