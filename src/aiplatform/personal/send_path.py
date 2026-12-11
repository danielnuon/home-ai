"""``mail.send``: the connector side of the send path (spec 20.8, 22.x ``mail.send``; Phase 16.2).

Decision 241. A draft to be sent is stored here as an immutable copy at drafting time, keyed by
its hash, which covers the sending account, principal, every recipient (to, cc, bcc), subject,
body and each attachment's SHA-256. The gate approves an action that names that hash. When the
approval is redeemed, ``SendPath.send``:

1. loads the stored copy by hash and re-hashes it, refusing a copy that no longer matches;
2. refuses unless the copy's account, principal, recipients and subject equal the approved
   action's arguments exactly, so the recipients the gate tiered are the ones that receive it
   (decision 238 b), and refuses a copy that is not ``kept``;
3. redeems the token with the gate, which re-checks the send switch, the token and the action;
4. claims the copy (``kept`` to ``sending`` in one UPDATE), so two approvals of the same draft
   can never both send it;
5. hands the stored copy, never a fresh read of the Drafts folder, to the sender, and records
   ``sent`` or ``failed``.

A token is spent before sending, so a failed send is recorded and never retried with it; a copy
left ``sending`` by a crash stays unsent until the Owner looks (never re-sent on its own). The
real sender (the Mac bridge's ``mail_send``) does not exist yet; ``MockSender`` stands in.
"""

import hashlib
import json
import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

OUTBOX_SCHEMA = """
CREATE TABLE IF NOT EXISTS outbox (
  draft_sha256 TEXT PRIMARY KEY, mail_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('kept', 'sending', 'sent', 'failed')),
  approval_id TEXT, message_id TEXT, error TEXT, kept_at REAL NOT NULL, done_at REAL
);
"""
"""The stored copies. A copy is never changed after it is kept; only its status moves."""


class SendError(RuntimeError):
    """A send the connector refuses or could not complete."""


@dataclass(frozen=True)
class OutgoingMail:
    """One message exactly as it will be sent; ``attachments`` are (name, SHA-256) pairs."""

    account: str
    principal: str
    to: tuple[str, ...]
    subject: str
    body: str = field(repr=False)
    cc: tuple[str, ...] = ()
    bcc: tuple[str, ...] = ()
    attachments: tuple[tuple[str, str], ...] = ()


def draft_hash(mail: OutgoingMail) -> str:
    """The SHA-256 of the message's canonical JSON (sorted keys, lists in their order)."""
    canonical = json.dumps(asdict(mail), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def mail_from_json(text: str) -> OutgoingMail:
    """An ``OutgoingMail`` from its stored JSON (lists back to tuples)."""
    data: dict[str, Any] = json.loads(text)
    return OutgoingMail(
        account=data["account"],
        principal=data["principal"],
        to=tuple(data["to"]),
        subject=data["subject"],
        body=data["body"],
        cc=tuple(data["cc"]),
        bcc=tuple(data["bcc"]),
        attachments=tuple((str(name), str(digest)) for name, digest in data["attachments"]),
    )


def action_for(mail: OutgoingMail, kind: str, context: dict[str, str]) -> dict[str, Any]:
    """The gate action that asks to send ``mail``, its arguments taken from the stored copy.

    Args:
        mail: The stored copy.
        kind: The message kind (``outbound.KINDS``).
        context: ``workspace``, ``data_class``, ``task_id``, ``tier`` and ``class``.

    Returns:
        The structured action for ``request_approval`` and, unchanged, for ``send``.
    """
    return {
        "tool": "mail.send",
        "args": {
            "draft_sha256": draft_hash(mail),
            "account": mail.account,
            "principal": mail.principal,
            "to": list(mail.to),
            "cc": list(mail.cc),
            "bcc": list(mail.bcc),
            "subject": mail.subject,
            "kind": kind,
        },
        "principal": mail.principal,
        **{key: context[key] for key in ("workspace", "data_class", "task_id", "tier", "class")},
    }


class Redeemer(Protocol):
    """Spends an approval token on an action (the gate client in production)."""

    def redeem(self, approval_id: str, token: str, action: dict[str, Any]) -> None:
        """Spend the token, or raise if the gate refuses."""
        ...


class MailSender(Protocol):
    """Sends one stored message and returns the provider's message id.

    A real sender must attach only files whose SHA-256 equals the pair in ``attachments``, and
    must refuse the send otherwise.
    """

    def send(self, mail: OutgoingMail) -> str:
        """Send ``mail``."""
        ...


class MockSender:
    """Records what would have been sent; ``fail`` makes the next send raise."""

    def __init__(self) -> None:
        """Start with nothing sent."""
        self.sent: list[OutgoingMail] = []
        self.fail = False

    def send(self, mail: OutgoingMail) -> str:
        """Record ``mail`` and return a fake message id.

        Args:
            mail: The message.

        Returns:
            ``mock-<n>``.

        Raises:
            SendError: ``fail`` was set; it is cleared.
        """
        if self.fail:
            self.fail = False
            raise SendError("the mock sender was told to fail")
        self.sent.append(mail)
        return f"mock-{len(self.sent)}"


class Outbox:
    """The stored copies, over a connection the caller owns (autocommit mode)."""

    def __init__(self, conn: sqlite3.Connection, clock: Callable[[], float]) -> None:
        """Create the table if needed and keep ``conn``."""
        conn.row_factory = sqlite3.Row
        conn.executescript(OUTBOX_SCHEMA)
        self.conn = conn
        self.clock = clock

    def keep(self, mail: OutgoingMail) -> str:
        """Store an immutable copy of ``mail`` and return its hash; keeping it twice is a no-op."""
        digest = draft_hash(mail)
        self.conn.execute(
            "INSERT OR IGNORE INTO outbox (draft_sha256, mail_json, status, kept_at) "
            "VALUES (?, ?, 'kept', ?)",
            (digest, json.dumps(asdict(mail), sort_keys=True), self.clock()),
        )
        return digest

    def claim(self, digest: str, approval_id: str) -> None:
        """Move a ``kept`` copy to ``sending`` under ``approval_id``, or refuse.

        Args:
            digest: The draft hash.
            approval_id: The redeemed approval.

        Raises:
            SendError: No ``kept`` copy has this hash (it was claimed or sent already).
        """
        cursor = self.conn.execute(
            "UPDATE outbox SET status = 'sending', approval_id = ? "
            "WHERE draft_sha256 = ? AND status = 'kept'",
            (approval_id, digest),
        )
        if cursor.rowcount != 1:
            raise SendError("that copy is no longer waiting to be sent")

    # Written by the local agent (s1, s2) ---------------------------------------------------

    def get(self, digest: str) -> tuple[OutgoingMail, str]:
        """The stored copy with this hash and its status.

        Args:
            digest: The draft hash.

        Returns:
            ``(mail_from_json(row["mail_json"]), row["status"])``.

        Raises:
            KeyError: No copy has this hash.
        """
        row = self.conn.execute(
            "SELECT mail_json, status FROM outbox WHERE draft_sha256 = ?",
            (digest,),
        ).fetchone()
        if row is None:
            raise KeyError(digest)
        return (mail_from_json(row["mail_json"]), row["status"])

    def finish(
        self, digest: str, status: str, *, approval_id: str, message_id: str | None, error: str
    ) -> None:
        """Record how a send ended: ``sent`` or ``failed``, with ``done_at = self.clock()``.

        Only a copy that ``claim`` moved to ``sending`` under this approval may finish
        (``UPDATE ... WHERE draft_sha256 = ? AND status = 'sending' AND approval_id = ?``);
        ``error`` is stored as None when empty.

        Args:
            digest: The draft hash.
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
            "UPDATE outbox SET status = ?, message_id = ?, error = ?, done_at = ? "
            "WHERE draft_sha256 = ? AND status = 'sending' AND approval_id = ?",
            (
                status,
                message_id,
                error or None,
                self.clock(),
                digest,
                approval_id,
            ),
        )
        if cursor.rowcount != 1:
            raise SendError("that copy is not being sent under this approval")


class SendPath:
    """Sends approved stored copies; see the module docstring for the order of checks."""

    def __init__(self, outbox: Outbox, gate: Redeemer, sender: MailSender) -> None:
        """Keep the outbox, the gate and the sender."""
        self.outbox = outbox
        self.gate = gate
        self.sender = sender

    def send(self, approval_id: str, token: str, action: dict[str, Any]) -> str:
        """Send the stored copy an approved ``mail.send`` action names.

        Args:
            approval_id: The approval.
            token: Its single-use token.
            action: The approved action, unchanged.

        Returns:
            The provider's message id.

        Raises:
            SendError: Not a ``mail.send``; no stored copy, a tampered copy, or one already
                sent; the copy differs from the approved arguments; or the sender failed.
        """  # noqa: DOC502 the gate's own refusal propagates from redeem
        args = action.get("args")
        if action.get("tool") != "mail.send" or not isinstance(args, dict):
            raise SendError("only an approved mail.send can be sent here")
        digest = str(args.get("draft_sha256", ""))
        try:
            mail, status = self.outbox.get(digest)
        except KeyError:
            raise SendError("no stored copy has that hash") from None
        if draft_hash(mail) != digest:
            raise SendError("the stored copy no longer matches its hash")
        if status != "kept":
            raise SendError(f"that copy is already {status}")
        expected = {
            "account": mail.account,
            "principal": mail.principal,
            "to": list(mail.to),
            "cc": list(mail.cc),
            "bcc": list(mail.bcc),
            "subject": mail.subject,
        }
        if any(args.get(key) != value for key, value in expected.items()):
            raise SendError("the stored copy differs from the approved message")
        self.gate.redeem(approval_id, token, action)
        self.outbox.claim(digest, approval_id)
        try:
            message_id = self.sender.send(mail)
        except Exception as exc:
            self.outbox.finish(
                digest, "failed", approval_id=approval_id, message_id=None, error=str(exc)
            )
            raise SendError(f"sending failed: {exc}") from exc
        self.outbox.finish(digest, "sent", approval_id=approval_id, message_id=message_id, error="")
        return message_id
