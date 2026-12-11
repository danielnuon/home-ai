"""Hypothesis property tests for cards() in the gate's pending cards module."""

import json
from datetime import UTC, datetime
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from control_center.backends.gate.cards import cards

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def row(approval_id: str, batch_id: str | None) -> dict[str, Any]:
    """A pending T2 reply row as the gate's `pending` op returns it."""
    action = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": ["pat@example.org"],
            "cc": [],
            "bcc": [],
            "subject": "Hi",
            "kind": "reply",
        },
        "workspace": "personal",
        "tier": "T2",
    }
    return {
        "id": approval_id,
        "class": "R",
        "data_class": "internal",
        "principal": "owner",
        "action_json": json.dumps(action),
        "rendered_card": f"card {approval_id}",
        "requested_at": 1000.0,
        "expires_at": 8200.0,
        "held_until": None,
        "batch_id": batch_id,
    }


layouts = st.lists(st.sampled_from([None, "bt_1", "bt_2", "bt_3"]), max_size=12)
"""Each element is one row's batch id (None for a single card); row ids are ap_0, ap_1, ..."""


@given(layouts)
def test_every_row_id_appears_exactly_once(layout: list[str | None]) -> None:
    """Every row id appears exactly once: as a single card's id or in a batch card's messages."""
    rows = [row(f"ap_{i}", b) for i, b in enumerate(layout)]
    result = cards(rows, {}, NOW)
    seen: set[str] = set()
    for card in result:
        if card.batch is not None:
            for msg in card.batch:
                assert msg.id not in seen, f"Duplicate row id {msg.id}"
                seen.add(msg.id)
        else:
            assert card.id not in seen, f"Duplicate row id {card.id}"
            seen.add(card.id)
    expected = {f"ap_{i}" for i in range(len(layout))}
    assert seen == expected


@given(layouts)
def test_card_count_equals_singles_plus_distinct_batches(layout: list[str | None]) -> None:
    """The number of cards equals singles plus distinct batch ids."""
    rows = [row(f"ap_{i}", b) for i, b in enumerate(layout)]
    result = cards(rows, {}, NOW)
    singles = sum(1 for b in layout if b is None)
    distinct_batches = len(set(b for b in layout if b is not None))
    assert len(result) == singles + distinct_batches


@given(layouts)
def test_card_order_follows_first_row_index(layout: list[str | None]) -> None:
    """Card order follows each card's first row: the first row index of each card is increasing."""
    rows = [row(f"ap_{i}", b) for i, b in enumerate(layout)]
    result = cards(rows, {}, NOW)
    first_row_indices: list[int] = []
    for card in result:
        if card.batch is not None:
            bid = card.id
            first_row_indices.append(next(i for i, b in enumerate(layout) if b == bid))
        else:
            first_row_indices.append(int(card.id.split("_")[1]))
    assert first_row_indices == sorted(first_row_indices)


@given(layouts)
def test_batch_card_message_ids_in_incoming_order(layout: list[str | None]) -> None:
    """A batch card's message ids are its rows' ids in incoming order."""
    rows = [row(f"ap_{i}", b) for i, b in enumerate(layout)]
    result = cards(rows, {}, NOW)
    for card in result:
        if card.batch is not None:
            bid = card.id
            batch_row_ids = [f"ap_{i}" for i, b in enumerate(layout) if b == bid]
            msg_ids = [msg.id for msg in card.batch]
            assert msg_ids == batch_row_ids


@given(
    layouts,
    st.dictionaries(
        st.sampled_from(["bt_1", "bt_2", "bt_3"]),
        st.sets(st.text(min_size=2, max_size=4, alphabet="ap_0123456789"), min_size=0, max_size=4),
        min_size=0,
        max_size=3,
    ),
)
def test_excluded_subset_controls_included(
    layout: list[str | None], excluded: dict[str, set[str]]
) -> None:
    """A message is included exactly when its id is not in the excluded subset for its batch."""
    rows = [row(f"ap_{i}", b) for i, b in enumerate(layout)]
    result = cards(rows, excluded, NOW)
    for card in result:
        if card.batch is not None:
            bid = card.id
            excluded_set = excluded.get(bid, set())
            for msg in card.batch:
                assert msg.included is (msg.id not in excluded_set)


@given(layouts)
def test_single_cards_no_batch_and_batch_ids_start_with_bt(layout: list[str | None]) -> None:
    """Single cards never have batch set; batch card ids always start with bt_."""
    rows = [row(f"ap_{i}", b) for i, b in enumerate(layout)]
    result = cards(rows, {}, NOW)
    for card in result:
        if card.batch is not None:
            assert card.id.startswith("bt_")
        else:
            assert card.batch is None
