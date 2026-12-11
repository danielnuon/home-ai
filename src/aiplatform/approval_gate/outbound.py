"""The send path's tiers and the contact allowlist (spec 11.6, 11.7, 20.8; Phase 16 slice 1).

Every outbound tool (``mail.send``, ``calendar.invite``, ``messages.send``) goes through the
gate, which decides the tier itself from the action's own recipients, never from the agent:

- T2 (class R): every recipient is on the allowlist for this principal and this message kind,
  and none is registered as a tenant or a lead.
- T3 (class C): anything else, including every ``notice`` and ``outreach`` message, whoever it
  goes to (11.6: allowlisting never covers them).

The requester states ``tier`` and ``class`` in its action, so the approved action and the
redeemed one hash the same; the gate refuses a request whose stated tier or class is lower than
the one it computes. A recipient it cannot normalize is refused outright rather than matched
loosely. The allowlist lives in ``gate.db`` and only the gate writes it: an entry is added only
by redeeming an approved ``contacts.allow`` card (11.6), while removing an entry or flagging a
recipient as a tenant or lead only adds friction and needs no proof.
"""

import re
import sqlite3
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

OUTBOUND_TOOLS: dict[str, str] = {
    "mail.send": "outbound.mail_send",
    "calendar.invite": "outbound.calendar_invite",
    "messages.send": "outbound.messages_send",
}
"""Each send tool and the setting that must be ``on`` before it can be requested or run."""

RECIPIENT_FIELDS: dict[str, tuple[str, ...]] = {
    "mail.send": ("to", "cc", "bcc"),
    "calendar.invite": ("attendees",),
    "messages.send": ("to",),
}
"""The argument lists the gate reads recipients from; every one counts (22.x ``mail.send``)."""

ARG_KEYS: dict[str, frozenset[str]] = {
    "mail.send": frozenset(
        {"draft_sha256", "account", "principal", "to", "cc", "bcc", "subject", "kind"}
    ),
    "calendar.invite": frozenset(
        {"event_sha256", "account", "principal", "attendees", "title", "start", "end", "kind"}
    ),
    "messages.send": frozenset({"message_sha256", "account", "principal", "to", "kind"}),
}
"""The only arguments a send may carry, so no recipient hides in a field the gate does not
read. The hash field binds the stored draft, event or message, whose own recipients the
connector must match against these lists before it sends (16.2)."""

KINDS: tuple[str, ...] = (
    "reply",
    "scheduling",
    "quote_request",
    "invitation",
    "notice",
    "outreach",
    "other",
)
"""Message kinds an action may state."""

ALLOWLISTABLE: frozenset[str] = frozenset({"reply", "scheduling", "quote_request", "invitation"})
"""Kinds an allowlist entry can cover; ``notice``, ``outreach`` and ``other`` are always T3."""

FLAGS: tuple[str, ...] = ("tenant", "lead")
"""Registered roles that make every message to a recipient T3 (11.6, 14.9 rule 5)."""

MAX_RECIPIENTS = 50
"""Most recipients one action may name [DEFAULT]."""

ALLOW_TOOL = "contacts.allow"
"""The class P card that adds one allowlist entry when the gate redeems it."""

_EMAIL = re.compile(
    r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"
)
_PHONE = re.compile(r"\+[1-9][0-9]{6,14}")


class OutboundError(ValueError):
    """A send action, recipient or allowlist change the gate refuses."""


@dataclass(frozen=True)
class Entry:
    """One allowlist entry as the tier check needs it."""

    address: str
    name: str
    domain: str
    principal: str
    kinds: frozenset[str]


@dataclass(frozen=True)
class Tier:
    """The gate's verdict on a send: ``T2``/``R`` or ``T3``/``C``, and why it is T3."""

    tier: str
    approval_class: str
    reasons: tuple[str, ...]


def normalize(address: object) -> str | None:
    """An address in the one form the allowlist stores, or None if it is not acceptable.

    Email: lower-cased ASCII ``local@domain``, no display name, no quotes, no comments, no
    IP-literal domain, at most 254 characters. Phone: E.164 (``+`` and 7-15 digits) after
    removing spaces, dashes, dots and parentheses. Anything else, including non-ASCII (an
    internationalized address could look like an allowlisted one), is None.

    Args:
        address: The value from the action.

    Returns:
        The normalized address, or None.
    """
    if not isinstance(address, str):
        return None
    text = address.strip()
    if not text.isascii() or len(text) > 254:
        return None
    if "@" in text:
        lowered = text.lower()
        return lowered if _EMAIL.fullmatch(lowered) else None
    phone = re.sub(r"[ ().-]", "", text)
    return phone if _PHONE.fullmatch(phone) else None


def recipients(tool: str, args: Mapping[str, Any]) -> tuple[str, ...]:
    """Every recipient of a send action, de-duplicated, in first-seen order.

    Each must already be in ``normalize`` form, so what the gate checks is exactly what the
    connector sends: no case, spacing or display-name variant of an allowlisted address.

    Args:
        tool: One of ``OUTBOUND_TOOLS``.
        args: The action's arguments.

    Returns:
        The recipients.

    Raises:
        OutboundError: Unknown tool or arguments; a recipient field that is not a list; a
            recipient not in ``normalize`` form; no recipients; or more than ``MAX_RECIPIENTS``.
    """
    if tool not in RECIPIENT_FIELDS:
        raise OutboundError(f"{tool!r} is not a send tool")
    extra = sorted(set(args) - ARG_KEYS[tool])
    if extra:
        raise OutboundError(f"a {tool} cannot carry {extra}")
    found: dict[str, None] = {}
    for field in RECIPIENT_FIELDS[tool]:
        values = args.get(field, [])
        if not isinstance(values, list):
            raise OutboundError(f"{field} must be a list")
        for value in values:
            address = normalize(value)
            if address is None or address != value:
                raise OutboundError(f"{field} must hold normalized addresses the gate can check")
            found[address] = None
    if not found:
        raise OutboundError("a send needs at least one recipient")
    if len(found) > MAX_RECIPIENTS:
        raise OutboundError(f"a send may name at most {MAX_RECIPIENTS} recipients")
    return tuple(found)


def classify(
    tool: str,
    args: Mapping[str, Any],
    entries: Mapping[str, Entry],
    flags: Mapping[str, str],
) -> Tier:
    """The tier of a send, from its recipients, kind and principal (11.6, 20.8).

    Args:
        tool: One of ``OUTBOUND_TOOLS``.
        args: The action's arguments; ``kind`` and ``principal`` are required strings.
        entries: Allowlist entries by normalized address (only those present matter).
        flags: Tenant or lead flags by normalized address.

    Returns:
        T2 when no reason applies; otherwise T3 with every reason, in recipient order.

    Raises:
        OutboundError: Unknown kind, missing principal, or bad recipients.
    """  # noqa: DOC502 recipients() raises for bad recipients
    kind = args.get("kind")
    principal = args.get("principal")
    if not isinstance(kind, str) or kind not in KINDS:
        raise OutboundError(f"unknown message kind {kind!r}")
    if not isinstance(principal, str) or not principal.strip():
        raise OutboundError("a send names its principal")
    reasons = [] if kind in ALLOWLISTABLE else [f"{kind} messages are always T3"]
    for address in recipients(tool, args):
        entry = entries.get(address)
        if address in flags:
            reasons.append(f"{address} is a registered {flags[address]}")
        elif entry is None:
            reasons.append(f"{address} is not allowlisted")
        elif entry.principal != principal:
            reasons.append(f"{address} is allowlisted for {entry.principal}, not {principal}")
        elif kind not in entry.kinds:
            reasons.append(f"{address} is not allowlisted for {kind}")
    if reasons:
        return Tier("T3", "C", tuple(reasons))
    return Tier("T2", "R", ())


def entry_from_args(args: Mapping[str, Any]) -> Entry:
    """The allowlist entry a ``contacts.allow`` card's arguments describe.

    Args:
        args: ``address``, ``name``, ``domain``, ``principal`` and ``kinds`` (a list).

    Returns:
        The entry.

    Raises:
        OutboundError: The address is not already normalized, a text field is blank or not a
            string, or ``kinds`` is empty, not a list, or holds a kind outside
            ``ALLOWLISTABLE``.
    """
    address = args.get("address")
    if not isinstance(address, str) or normalize(address) != address:
        raise OutboundError("the address must be given in normalized form")
    texts = {}
    for key in ("name", "domain", "principal"):
        value = args.get(key)
        if not isinstance(value, str) or not value.strip():
            raise OutboundError(f"{key} is required")
        texts[key] = value.strip()
    kinds = args.get("kinds")
    if not isinstance(kinds, list) or not kinds:
        raise OutboundError("kinds must be a non-empty list")
    if any(not isinstance(kind, str) or kind not in ALLOWLISTABLE for kind in kinds):
        raise OutboundError(f"an allowlist entry covers only {sorted(ALLOWLISTABLE)}")
    return Entry(address, texts["name"], texts["domain"], texts["principal"], frozenset(kinds))


class Allowlist:
    """The ``contacts_allowlist`` and ``recipient_flags`` tables of ``gate.db``.

    The gate holds its own lock around every call; this class adds none. ``kinds`` are stored
    in ``allowed_kinds`` as a comma-separated, sorted list.
    """

    def __init__(self, db: sqlite3.Connection, clock: Callable[[], float]) -> None:
        """Keep the gate's connection and clock."""
        self._db = db
        self._clock = clock

    # Written by Claude ---------------------------------------------------------------------

    def lookup(self, addresses: Iterable[str]) -> dict[str, Entry]:
        """The entries for those of ``addresses`` that are allowlisted."""
        wanted = list(addresses)
        if not wanted:
            return {}
        marks = ",".join("?" * len(wanted))
        rows = self._db.execute(
            f"SELECT * FROM contacts_allowlist WHERE address IN ({marks})", wanted
        ).fetchall()
        return {row["address"]: _entry(row) for row in rows}

    def flags(self, addresses: Iterable[str]) -> dict[str, str]:
        """The tenant or lead flag of those of ``addresses`` that carry one."""
        wanted = list(addresses)
        if not wanted:
            return {}
        marks = ",".join("?" * len(wanted))
        rows = self._db.execute(
            f"SELECT address, flag FROM recipient_flags WHERE address IN ({marks})", wanted
        ).fetchall()
        return {row["address"]: row["flag"] for row in rows}

    def add(self, entry: Entry, approval_id: str) -> None:
        """Insert or replace an entry; called only by the gate after redeeming its card.

        Args:
            entry: From ``entry_from_args`` on the approved card.
            approval_id: The card it came from.
        """
        self._db.execute(
            "INSERT OR REPLACE INTO contacts_allowlist (address, name, domain, principal, "
            "allowed_kinds, approval_id, added) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                entry.address,
                entry.name,
                entry.domain,
                entry.principal,
                ",".join(sorted(entry.kinds)),
                approval_id,
                self._clock(),
            ),
        )

    # Written by the local agent (o1-o3) ----------------------------------------------------

    def remove(self, address: str) -> bool:
        """Remove an entry at once (tightening needs no proof, 7.4 rule 3).

        Args:
            address: Normalized with ``normalize`` first; a value it refuses removes nothing.

        Returns:
            Whether an entry was removed.
        """
        normalized = normalize(address)
        if normalized is None:
            return False
        cursor = self._db.execute("DELETE FROM contacts_allowlist WHERE address = ?", (normalized,))
        return cursor.rowcount > 0

    def entries(self) -> list[Entry]:
        """Every entry, ordered by ``domain``, then ``name``, then ``address``.

        Returns:
            The entries, built with ``_entry``.
        """
        rows = self._db.execute(
            "SELECT * FROM contacts_allowlist ORDER BY domain, name, address"
        ).fetchall()
        return [_entry(row) for row in rows]

    def flag(self, address: str, flag: str) -> None:
        """Register a recipient as a tenant or lead, so every message to them is T3.

        Stored with ``INSERT OR REPLACE`` into ``recipient_flags (address, flag, added)`` with
        ``added = self._clock()``. Flagging only adds friction, so it needs no proof.

        Args:
            address: Normalized with ``normalize`` first.
            flag: One of ``FLAGS``.

        Raises:
            OutboundError: ``normalize`` refuses the address, or the flag is unknown.
        """
        normalized = normalize(address)
        if normalized is None:
            raise OutboundError(f"cannot normalize address: {address!r}")
        if flag not in FLAGS:
            raise OutboundError(f"unknown flag: {flag!r}")
        self._db.execute(
            "INSERT OR REPLACE INTO recipient_flags (address, flag, added) VALUES (?, ?, ?)",
            (normalized, flag, self._clock()),
        )


def _entry(row: sqlite3.Row) -> Entry:
    """An ``Entry`` from a ``contacts_allowlist`` row."""
    kinds = row["allowed_kinds"]
    return Entry(
        address=row["address"],
        name=row["name"],
        domain=row["domain"],
        principal=row["principal"],
        kinds=frozenset(kinds.split(",")) if kinds else frozenset(),
    )
