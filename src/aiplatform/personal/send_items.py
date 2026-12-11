"""``calendar.invite`` and ``messages.send``: the connector side of their send path (Phase 16.4).

Decision 248. These follow ``mail.send`` (``send_path.py``, decision 241) step for step. An
invitation or a text to be sent is stored as an immutable copy at drafting time, keyed by a hash
that covers its tool and every field (account, principal, every recipient, and the title, times
and notes of an invitation or the body of a text). The gate approves an action that names that
hash (``event_sha256`` or ``message_sha256``). When the approval is redeemed,
``ItemSendPath.send``:

1. loads the stored copy by hash, refuses one stored for another tool, and re-hashes it;
2. refuses a copy that is not ``kept``, and refuses unless its account, principal, recipients
   and (for an invitation) title, start and end equal the approved action's arguments exactly;
3. redeems the token with the gate, which re-checks the per-tool send switch
   (``outbound.calendar_invite``, ``outbound.messages_send``), the token and the action;
4. claims the copy (``kept`` to ``sending`` in one UPDATE), so it can be sent only once;
5. hands the stored copy to that tool's sender and records ``sent`` or ``failed``.

A token is spent before sending, so a failed send is never retried with it. The real senders
(the Mac bridge's Calendar and Messages adapters) do not exist yet; ``MockItemSender`` stands in.
"""

import hashlib
import json
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from aiplatform.personal.send_path import Redeemer, SendError

ITEMS_SCHEMA = """
CREATE TABLE IF NOT EXISTS sent_items (
  sha256 TEXT PRIMARY KEY, tool TEXT NOT NULL, item_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('kept', 'sending', 'sent', 'failed')),
  approval_id TEXT, message_id TEXT, error TEXT, kept_at REAL NOT NULL, done_at REAL
);
"""
"""The stored copies of both tools. A copy is never changed after it is kept."""

INVITE = "calendar.invite"
TEXT = "messages.send"


@dataclass(frozen=True)
class OutgoingInvite:
    """One calendar invitation exactly as it will be sent.

    ``start`` and ``end`` are ISO 8601 times with an offset, as the drafter wrote them; the hash
    covers them as text, so the approved times are the sent times.
    """

    account: str
    principal: str
    attendees: tuple[str, ...]
    title: str
    start: str
    end: str
    location: str = ""
    notes: str = field(default="", repr=False)


@dataclass(frozen=True)
class OutgoingText:
    """One text message exactly as it will be sent."""

    account: str
    principal: str
    to: tuple[str, ...]
    body: str = field(repr=False)


Item = OutgoingInvite | OutgoingText


def item_hash(tool: str, item: Item) -> str:
    """The SHA-256 of ``{"tool": tool, "item": asdict(item)}`` as canonical JSON."""
    canonical = json.dumps({"tool": tool, "item": asdict(item)}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def invite_args(invite: OutgoingInvite) -> dict[str, Any]:
    """The approved arguments a stored invitation must equal before it is sent."""
    return {
        "account": invite.account,
        "principal": invite.principal,
        "attendees": list(invite.attendees),
        "title": invite.title,
        "start": invite.start,
        "end": invite.end,
    }


def text_args(text: OutgoingText) -> dict[str, Any]:
    """The approved arguments a stored text must equal before it is sent."""
    return {"account": text.account, "principal": text.principal, "to": list(text.to)}


# Readers and action builders ---------------------------------------------------------------


def invite_from_json(text: str) -> OutgoingInvite:
    """An ``OutgoingInvite`` from ``json.dumps(asdict(invite))`` (``attendees`` back to a tuple).

    Every field is read by name with ``data[...]``, so a missing field raises ``KeyError``.

    Args:
        text: The stored JSON.

    Returns:
        The invitation.
    """
    data: dict[str, Any] = json.loads(text)
    return OutgoingInvite(
        account=data["account"],
        principal=data["principal"],
        attendees=tuple(data["attendees"]),
        title=data["title"],
        start=data["start"],
        end=data["end"],
        location=data["location"],
        notes=data["notes"],
    )


def text_from_json(text: str) -> OutgoingText:
    """An ``OutgoingText`` from ``json.dumps(asdict(message))`` (``to`` back to a tuple).

    Every field is read by name with ``data[...]``, so a missing field raises ``KeyError``.

    Args:
        text: The stored JSON.

    Returns:
        The text message.
    """
    data: dict[str, Any] = json.loads(text)
    return OutgoingText(
        account=data["account"],
        principal=data["principal"],
        to=tuple(data["to"]),
        body=data["body"],
    )


def invite_action(invite: OutgoingInvite, kind: str, context: Mapping[str, str]) -> dict[str, Any]:
    """The gate action that asks to send ``invite``, its arguments taken from the stored copy.

    ``{"tool": INVITE, "args": {"event_sha256": item_hash(INVITE, invite), **invite_args(invite),
    "kind": kind}, "principal": invite.principal}`` plus ``workspace``, ``data_class``,
    ``task_id``, ``tier`` and ``class`` copied from ``context``.

    Args:
        invite: The stored copy.
        kind: The message kind (``outbound.KINDS``).
        context: ``workspace``, ``data_class``, ``task_id``, ``tier`` and ``class``.

    Returns:
        The structured action for ``request_approval`` and, unchanged, for ``send``.
    """
    return {
        "tool": INVITE,
        "args": {"event_sha256": item_hash(INVITE, invite), **invite_args(invite), "kind": kind},
        "principal": invite.principal,
        **{key: context[key] for key in ("workspace", "data_class", "task_id", "tier", "class")},
    }


def text_action(text: OutgoingText, kind: str, context: Mapping[str, str]) -> dict[str, Any]:
    """The gate action that asks to send ``text``, its arguments taken from the stored copy.

    ``{"tool": TEXT, "args": {"message_sha256": item_hash(TEXT, text), **text_args(text),
    "kind": kind}, "principal": text.principal}`` plus ``workspace``, ``data_class``,
    ``task_id``, ``tier`` and ``class`` copied from ``context``.

    Args:
        text: The stored copy.
        kind: The message kind (``outbound.KINDS``).
        context: ``workspace``, ``data_class``, ``task_id``, ``tier`` and ``class``.

    Returns:
        The structured action for ``request_approval`` and, unchanged, for ``send``.
    """
    return {
        "tool": TEXT,
        "args": {"message_sha256": item_hash(TEXT, text), **text_args(text), "kind": kind},
        "principal": text.principal,
        **{key: context[key] for key in ("workspace", "data_class", "task_id", "tier", "class")},
    }


@dataclass(frozen=True)
class SendKind:
    """How one tool's stored copies are named, read and matched."""

    hash_field: str
    load: Callable[[str], Item]
    expected: Callable[[Any], dict[str, Any]]


KINDS: dict[str, SendKind] = {
    INVITE: SendKind("event_sha256", invite_from_json, invite_args),
    TEXT: SendKind("message_sha256", text_from_json, text_args),
}
"""The tools this module sends."""


class ItemSender(Protocol):
    """Sends one stored copy and returns the provider's id."""

    def send(self, item: Item) -> str:
        """Send ``item``."""
        ...


class MockItemSender:
    """Records what would have been sent; ``fail`` makes the next send raise."""

    def __init__(self) -> None:
        """Start with nothing sent."""
        self.sent: list[Item] = []
        self.fail = False

    def send(self, item: Item) -> str:
        """Record ``item`` and return a fake id.

        Args:
            item: The invitation or text.

        Returns:
            ``mock-<n>``.

        Raises:
            SendError: ``fail`` was set; it is cleared.
        """
        if self.fail:
            self.fail = False
            raise SendError("the mock sender was told to fail")
        self.sent.append(item)
        return f"mock-{len(self.sent)}"


class ItemStore:
    """The stored copies, over a connection the caller owns (autocommit mode)."""

    def __init__(self, conn: sqlite3.Connection, clock: Callable[[], float]) -> None:
        """Create the table if needed and keep ``conn``."""
        conn.row_factory = sqlite3.Row
        conn.executescript(ITEMS_SCHEMA)
        self.conn = conn
        self.clock = clock

    def keep(self, tool: str, item: Item) -> str:
        """Store an immutable copy of ``item`` for ``tool`` and return its hash; twice is a no-op.

        Args:
            tool: ``INVITE`` or ``TEXT``.
            item: The copy.

        Returns:
            Its hash.

        Raises:
            SendError: An unknown tool, or an item of the other tool's type.
        """
        wanted = {INVITE: OutgoingInvite, TEXT: OutgoingText}.get(tool)
        if wanted is None or not isinstance(item, wanted):
            raise SendError(f"cannot keep that item for {tool!r}")
        digest = item_hash(tool, item)
        self.conn.execute(
            "INSERT OR IGNORE INTO sent_items (sha256, tool, item_json, status, kept_at) "
            "VALUES (?, ?, ?, 'kept', ?)",
            (digest, tool, json.dumps(asdict(item), sort_keys=True), self.clock()),
        )
        return digest

    def claim(self, digest: str, approval_id: str) -> None:
        """Move a ``kept`` copy to ``sending`` under ``approval_id``, or refuse.

        Args:
            digest: The copy's hash.
            approval_id: The redeemed approval.

        Raises:
            SendError: No ``kept`` copy has this hash (it was claimed or sent already).
        """
        cursor = self.conn.execute(
            "UPDATE sent_items SET status = 'sending', approval_id = ? "
            "WHERE sha256 = ? AND status = 'kept'",
            (approval_id, digest),
        )
        if cursor.rowcount != 1:
            raise SendError("that copy is no longer waiting to be sent")

    def get(self, digest: str) -> tuple[str, str, str]:
        """The stored copy with this hash: ``(tool, item_json, status)`` from its row.

        Args:
            digest: The copy's hash.

        Returns:
            ``(row["tool"], row["item_json"], row["status"])``.

        Raises:
            KeyError: No copy has this hash.
        """
        row = self.conn.execute(
            "SELECT tool, item_json, status FROM sent_items WHERE sha256 = ?", (digest,)
        ).fetchone()
        if row is None:
            raise KeyError(digest)
        return str(row["tool"]), str(row["item_json"]), str(row["status"])

    def finish(
        self, digest: str, status: str, *, approval_id: str, message_id: str | None, error: str
    ) -> None:
        """Record how a send ended: ``sent`` or ``failed``, with ``done_at = self.clock()``.

        Only a copy that ``claim`` moved to ``sending`` under this approval may finish
        (``UPDATE sent_items ... WHERE sha256 = ? AND status = 'sending' AND approval_id = ?``);
        ``error`` is stored as None when empty.

        Args:
            digest: The copy's hash.
            status: ``sent`` or ``failed``.
            approval_id: The approval that was redeemed.
            message_id: The provider's id when sent, else None.
            error: Why it failed, or ``""``.

        Raises:
            SendError: Unknown status, or no copy with this hash is ``sending`` under
                ``approval_id``.
        """
        if status not in ("sent", "failed"):
            raise SendError("status must be sent or failed")
        cursor = self.conn.execute(
            "UPDATE sent_items SET status = ?, message_id = ?, error = ?, done_at = ? "
            "WHERE sha256 = ? AND status = 'sending' AND approval_id = ?",
            (status, message_id, error or None, self.clock(), digest, approval_id),
        )
        if cursor.rowcount != 1:
            raise SendError("that copy is not being sent under this approval")


class ItemSendPath:
    """Sends approved stored copies; see the module docstring for the order of checks."""

    def __init__(self, store: ItemStore, gate: Redeemer, senders: Mapping[str, ItemSender]) -> None:
        """Keep the store, the gate and one sender per tool."""
        self.store = store
        self.gate = gate
        self.senders = dict(senders)

    def _approved_copy(self, tool: str, args: Mapping[str, Any]) -> tuple[str, Item]:
        """The stored copy an approved action names, after every check before the redeem.

        Args:
            tool: The action's tool, one of ``KINDS``.
            args: The action's arguments.

        Returns:
            The copy's hash and the copy.

        Raises:
            SendError: No copy, another tool's copy, a tampered or used copy, or a copy that
                differs from the approved arguments.
        """
        kind = KINDS[tool]
        digest = str(args.get(kind.hash_field, ""))
        try:
            stored_tool, item_json, status = self.store.get(digest)
        except KeyError:
            raise SendError("no stored copy has that hash") from None
        if stored_tool != tool:
            raise SendError("that copy was stored for another tool")
        item = kind.load(item_json)
        if item_hash(tool, item) != digest:
            raise SendError("the stored copy no longer matches its hash")
        if status != "kept":
            raise SendError(f"that copy is already {status}")
        if any(args.get(key) != value for key, value in kind.expected(item).items()):
            raise SendError("the stored copy differs from the approved one")
        return digest, item

    def send(self, approval_id: str, token: str, action: dict[str, Any]) -> str:
        """Send the stored copy an approved ``calendar.invite`` or ``messages.send`` names.

        Args:
            approval_id: The approval.
            token: Its single-use token.
            action: The approved action, unchanged.

        Returns:
            The provider's id.

        Raises:
            SendError: Not one of these tools or no sender for it; any check in
                ``_approved_copy``; or the sender failed.
        """  # noqa: DOC502 the gate's own refusal propagates from redeem
        tool, args = action.get("tool"), action.get("args")
        if tool not in KINDS or not isinstance(args, dict):
            raise SendError("only an approved calendar.invite or messages.send is sent here")
        sender = self.senders.get(tool)
        if sender is None:
            raise SendError(f"no sender for {tool} yet")
        digest, item = self._approved_copy(tool, args)
        self.gate.redeem(approval_id, token, action)
        self.store.claim(digest, approval_id)
        try:
            message_id = sender.send(item)
        except Exception as exc:
            self.store.finish(
                digest, "failed", approval_id=approval_id, message_id=None, error=str(exc)
            )
            raise SendError(f"sending failed: {exc}") from exc
        self.store.finish(digest, "sent", approval_id=approval_id, message_id=message_id, error="")
        return message_id
