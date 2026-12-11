"""The real gate's pending cards as Brain's approval cards (spec 11.3, 11.6; decision 247).

The gate's `pending` op returns one row per pending approval: the `approvals` columns except
`token_hash`, plus `held_until` (quiet hours, 11.8) and `batch_id` (the batch card it belongs
to, or None). These functions turn those rows into `Approval` cards, with the items of one batch
folded into a single card whose id is the batch id and whose messages can be unticked.

Every field shown comes from the row the gate wrote, never from Brain: the summary is the gate's
own `rendered_card`, the tier and class are the ones the gate checked. The functions are pure;
`GateBridge` calls them and keeps the unticked messages of each batch.
"""

import json
from collections.abc import Mapping, Sequence, Set
from datetime import UTC, datetime
from typing import Any

from aiplatform.approval_gate import outbound
from control_center.contract.common import Department
from control_center.contract.gate import Approval, BatchMessage

Row = Mapping[str, Any]
"""One row of the gate's `pending` op."""

TITLES: dict[str, str] = {
    "mail.send": "Send an email",
    "calendar.invite": "Send a calendar invite",
    "messages.send": "Send a text message",
}
"""A card's title by the action's tool; any other tool is titled ``Run <tool>``."""

DEPARTMENTS: dict[str, Department] = {
    "mail": "personal",
    "calendar": "personal",
    "messages": "personal",
    "contacts": "personal",
}
"""A card's department by the tool's family (the part before the first dot); else engineering."""

FALLBACK_EMPLOYEE = "Assistant"
"""The name shown when the action names no requesting ``role``."""

BATCH_TITLE = "Send {count} messages"
"""A batch card's title, with ``count`` the number of items in the batch."""


def when(seconds: float | None) -> datetime | None:
    """A gate time (Unix seconds) as an aware UTC datetime; None stays None."""
    return None if seconds is None else datetime.fromtimestamp(seconds, UTC)


def _recipient(tool: str, args: Mapping[str, Any]) -> str | None:
    """Return the recipient string for an outbound tool, or None on error."""
    try:
        addrs = outbound.recipients(tool, args)
    except outbound.OutboundError:
        return None
    if not addrs:
        return None
    first = addrs[0]
    n = len(addrs) - 1
    if n > 0:
        return f"{first} and {n} more"
    return first


def card(row: Row, now: datetime) -> Approval:
    """One pending approval as a card.

    Fields, all from ``row`` and its ``action_json`` (a JSON object with ``tool`` and ``args``):

    - ``id`` the row's id; ``state`` "pending"; ``approval_class`` the row's ``class``;
      ``data_class`` the row's ``data_class``; ``principal`` the row's principal, or "" if None.
    - ``title`` from ``TITLES`` by tool, else ``f"Run {tool}"``.
    - ``employee_name`` the action's ``role`` when it is a non-empty string, else
      ``FALLBACK_EMPLOYEE``; ``department`` from ``DEPARTMENTS`` by the tool's family, else
      "engineering"; ``domain`` the action's ``workspace``.
    - ``tier`` the action's ``tier`` when it is "T2" or "T3", else None.
    - ``recipient``: for a tool in ``outbound.OUTBOUND_TOOLS``, the first of
      ``outbound.recipients(tool, args)`` followed by ``f" and {n} more"`` when there are n > 0
      others; None for any other tool, or when ``recipients`` raises ``OutboundError``.
    - ``summary`` the row's ``rendered_card``; ``draft`` None (the gate never holds the body).
    - ``expires_at`` and ``held_until`` from the row's times through `when`.
    - ``needs_step_up`` True when the class is "C" or the data class is "restricted" (the
      Brain column of `approvals.requirement`).

    Args:
        row: One row of the gate's `pending` op.
        now: The current time (unused by single cards; kept so every builder takes it).

    Returns:
        The card.
    """
    del now
    action = json.loads(row["action_json"])
    tool = action["tool"]
    args = action["args"]
    family = tool.split(".", 1)[0]
    role = action.get("role")
    employee_name = role if isinstance(role, str) and role else FALLBACK_EMPLOYEE
    department = DEPARTMENTS.get(family, "engineering")
    domain = action.get("workspace", "")
    title = TITLES.get(tool, f"Run {tool}")
    tier = action.get("tier") if action.get("tier") in ("T2", "T3") else None
    recipient = _recipient(tool, args) if tool in outbound.OUTBOUND_TOOLS else None
    needs_step_up = row["class"] == "C" or row["data_class"] == "restricted"
    principal = row.get("principal") or ""
    return Approval(
        id=row["id"],
        title=title,
        employee_name=employee_name,
        department=department,
        domain=domain,
        data_class=row["data_class"],
        approval_class=row["class"],
        tier=tier,
        principal=principal,
        recipient=recipient,
        summary=row["rendered_card"],
        draft=None,
        expires_at=when(row.get("expires_at")),
        held_until=when(row.get("held_until")),
        needs_step_up=needs_step_up,
        state="pending",
    )


def batch_card(batch_id: str, rows: Sequence[Row], excluded: Set[str], now: datetime) -> Approval:
    """The items of one batch as a single card.

    Built from ``card(rows[0], now)`` with these changes: ``id`` is ``batch_id``; ``title`` is
    ``BATCH_TITLE`` with the number of rows; ``recipient`` None; ``needs_step_up`` True when any
    item's card needs it; ``expires_at`` the earliest item expiry; ``held_until`` the latest
    item hold, or None when none is held; ``batch`` one `BatchMessage` per row in order, with
    ``id`` the row's id, ``recipient`` and ``summary`` from that row's own card, and
    ``included`` False exactly when the row's id is in ``excluded``.

    Args:
        batch_id: The batch.
        rows: Its pending items, in the batch's order; at least one.
        excluded: The item ids the Owner unticked.
        now: The current time.

    Returns:
        The batch card.
    """
    items = [card(r, now) for r in rows]
    first = items[0]
    expires_at = min((i.expires_at for i in items if i.expires_at is not None), default=None)
    held_until = max((i.held_until for i in items if i.held_until is not None), default=None)
    needs_step_up = any(i.needs_step_up for i in items)
    batch_msgs = [
        BatchMessage(
            id=r["id"],
            recipient=item.recipient or "",
            summary=item.summary,
            included=r["id"] not in excluded,
        )
        for r, item in zip(rows, items, strict=True)
    ]
    return first.model_copy(
        update={
            "id": batch_id,
            "title": BATCH_TITLE.format(count=len(rows)),
            "recipient": None,
            "needs_step_up": needs_step_up,
            "expires_at": expires_at,
            "held_until": held_until,
            "batch": batch_msgs,
        },
    )


def cards(rows: Sequence[Row], excluded: Mapping[str, Set[str]], now: datetime) -> list[Approval]:
    """Every pending row as cards, oldest first, with each batch folded into one card.

    A row whose ``batch_id`` is None becomes ``card(row, now)``. Rows sharing a ``batch_id``
    become one ``batch_card(batch_id, those_rows, excluded.get(batch_id, set()), now)``, placed
    where the batch's first row was, its rows in their incoming order. Rows arrive oldest first.

    Args:
        rows: The gate's `pending` rows.
        excluded: The unticked item ids by batch id.
        now: The current time.

    Returns:
        The cards.
    """
    order: list[tuple[str | None, list[Row]]] = []
    batch_rows: dict[str, list[Row]] = {}

    for row in rows:
        bid = row.get("batch_id")
        if bid is None:
            order.append((None, [row]))
        else:
            if bid not in batch_rows:
                batch_rows[bid] = []
                order.append((bid, batch_rows[bid]))
            batch_rows[bid].append(row)

    result: list[Approval] = []
    for bid, rows_list in order:
        if bid is None:
            result.append(card(rows_list[0], now))
        else:
            result.append(
                batch_card(bid, rows_list, excluded.get(bid, set()), now),
            )

    return result
