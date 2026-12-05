"""Owner corrections become deterministic rules (spec 20.12, 20.4).

When the Owner corrects a case's principal, domain or category, the correction is stored as a
rule keyed by the sender, so the next message from that sender is routed by code rather than by
the model. Rules start unconfirmed and are reviewed in the weekly review.
"""

import json
from dataclasses import dataclass

from aiplatform.personal.store import Records

KINDS = ("routing", "categorization")
MATCH_KEYS = ("sender", "sender_domain")
RESULT_KEYS = {
    "routing": frozenset({"principal", "domain"}),
    "categorization": frozenset({"category"}),
}


@dataclass(frozen=True)
class Route:
    """What the rules say about one sender; None where no rule applies."""

    principal: str | None = None
    domain: str | None = None
    category: str | None = None


def sender_key(sender: str) -> str:
    """Return the bare lower-case address in a sender such as ``"Ann <Ann@X.org>"``."""
    lt = sender.rfind("<")
    gt = sender.find(">", lt + 1) if lt != -1 else -1
    address = sender[lt + 1 : gt] if gt != -1 else sender
    return address.strip().lower()


def _checked(kind: str, match: dict[str, str], result: dict[str, str]) -> dict[str, str]:
    """Return ``match`` with its value lower-cased, or raise ValueError."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if len(match) != 1 or next(iter(match)) not in MATCH_KEYS:
        raise ValueError(f"match must have exactly one key from {MATCH_KEYS}")
    allowed = RESULT_KEYS[kind]
    keys = set(result)
    if not keys or not keys <= allowed or (kind == "categorization" and keys != allowed):
        raise ValueError(f"a {kind} result takes keys from {sorted(allowed)}")
    values = [*match.values(), *result.values()]
    if not all(isinstance(v, str) and v.strip() for v in values):
        raise ValueError("match and result values must be non-empty strings")
    return {key: value.strip().lower() for key, value in match.items()}


def add_correction(
    records: Records, kind: str, match: dict[str, str], result: dict[str, str], now: str
) -> str:
    """Store an Owner correction as a rule and return its id.

    Args:
        records: The personal records store.
        kind: ``routing`` or ``categorization``.
        match: ``{"sender": address}`` or ``{"sender_domain": domain}``.
        result: For routing, ``principal`` and/or ``domain``; for categorization, ``category``.
        now: The time to stamp as created (ISO 8601, UTC).

    Returns:
        The rule's id. A kind, match or result the rules table does not take raises
        ``ValueError``.
    """
    match_json = json.dumps(_checked(kind, match, result), sort_keys=True)
    row = records.conn.execute(
        "SELECT id, result_json FROM rules WHERE kind = ? AND match_json = ?", (kind, match_json)
    ).fetchone()
    if row is not None:
        merged = {**json.loads(row["result_json"]), **result}
        changes = {"result_json": json.dumps(merged, sort_keys=True), "confirmed": 0}
        records.update("rules", str(row["id"]), changes, actor="owner")
        return str(row["id"])
    values = {
        "kind": kind,
        "match_json": match_json,
        "result_json": json.dumps(result, sort_keys=True),
        "source": "owner_correction",
        "created": now,
        "confirmed": 0,
    }
    return records.insert("rules", values, actor="owner")


def route_for(records: Records, sender: str) -> Route:
    """Return the route the rules give a sender.

    Args:
        records: The personal records store.
        sender: The message's sender, in any form ``sender_key`` accepts.

    Returns:
        The route.
    """
    key = sender_key(sender)
    domain = key.rpartition("@")[2] if "@" in key else ""
    by_sender: dict[str, str] = {}
    by_domain: dict[str, str] = {}
    rows = records.conn.execute("SELECT match_json, result_json FROM rules ORDER BY created, id")
    for row in rows:
        match = json.loads(row["match_json"])
        if match == {"sender": key}:
            by_sender.update(json.loads(row["result_json"]))
        elif domain and match == {"sender_domain": domain}:
            by_domain.update(json.loads(row["result_json"]))
    merged = {**by_domain, **by_sender}
    return Route(merged.get("principal"), merged.get("domain"), merged.get("category"))


def correct_case(  # noqa: PLR0913 -- one correction's fields
    records: Records,
    case_id: str,
    sender: str,
    now: str,
    *,
    principal: str | None = None,
    domain: str | None = None,
) -> str:
    """Apply an Owner correction to a case and record it as a routing rule.

    Args:
        records: The personal records store.
        case_id: The case the Owner corrected.
        sender: The sender of the message the case came from.
        now: The time of the correction (ISO 8601, UTC).
        principal: The corrected principal, if it changed.
        domain: The corrected domain, if it changed.

    Returns:
        The id of the routing rule.

    Raises:
        ValueError: Neither ``principal`` nor ``domain`` was given.
    """
    changes = {k: v for k, v in (("principal", principal), ("domain", domain)) if v is not None}
    if not changes:
        raise ValueError("a correction names a principal, a domain or both")
    records.update("cases", case_id, changes, actor="owner")
    return add_correction(records, "routing", {"sender": sender_key(sender)}, changes, now)
