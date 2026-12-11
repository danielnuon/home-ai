"""Approval requests, decisions and single-use tokens (spec 11.2–11.4, 11.7).

1. A requester (the tool server or the pipeline engine) sends a structured action. The gate
   canonicalizes and hashes it and renders the card itself; the requester's own description is
   shown only as a labeled quote.
2. The Owner decides with the proof the class needs. Nothing is approved by timeout or absence.
3. An approval returns a single-use token bound to the hash. The requester redeems the token with
   the action it is about to run; the gate re-hashes it and refuses a changed action, a used
   token, or one past its execution window.
"""

import json
import secrets
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from aiplatform.approval_gate.canonical import action_hash, token_hash

ApprovalClass = Literal["P", "R", "C"]
Channel = Literal["control_center", "discord", "cli"]

EXPIRY_SECONDS = {"P": 7 * 24 * 3600, "R": 2 * 3600, "C": 2 * 3600}
"""How long a pending card waits (spec 11.2). Class P parks after 7 days rather than expiring."""
EXECUTE_WINDOW = 15 * 60
"""An approved action must run within 15 minutes or the approval lapses (spec 11.2)."""
UNDO_SECONDS = 8
"""The gate holds an approved action this long so the Owner can undo it (spec 7.15)."""
MAX_REQUESTS_PER_HOUR = 5
"""More than this from one task in an hour cancels the task (spec 11.4); a batch counts once."""
TOTP_REUSE_SECONDS = 15 * 60
"""``stepup.step_up_minutes`` (11.7): how long an accepted code covers later send approvals."""

REQUIRED_FIELDS = ("tool", "args", "workspace", "data_class", "class", "task_id", "requested_by")


class ApprovalError(Exception):
    """A request, decision or redemption was refused. `code` is stable for callers."""

    def __init__(self, code: str, message: str) -> None:
        """Keep a machine-readable `code` with the Owner-facing message."""
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Requirement:
    """The proof a decision needs in each front end (spec 11.7)."""

    control_center: str
    discord: str
    reusable: bool = False
    """The Discord TOTP may be skipped when one was accepted in the last ``TOTP_REUSE_SECONDS``."""


def requirement(approval_class: str, data_class: str, *, sends: bool = False) -> Requirement:
    """The proof needed to approve. Denying never needs a proof.

    A send outside the house (``sends``) approved in Discord needs a TOTP code even at class R
    (decision 102): a Discord button proves only that a session token pressed it. Only that
    send-only code may be reused within 15 minutes (11.7, decision 246); class C and restricted
    approvals always ask.
    """
    if approval_class == "C" or data_class == "restricted":
        return Requirement(control_center="passkey", discord="totp")
    if sends:
        return Requirement(control_center="none", discord="totp", reusable=True)
    return Requirement(control_center="none", discord="none")


def _one_line(value: Any) -> str:
    """A requester-supplied value as one line.

    Control characters (line breaks) are escaped, so the value cannot add a line to the card,
    such as a second "Exact action".
    """
    text = str(value)
    if any(ord(ch) < 32 or 0x7F <= ord(ch) < 0xA0 or ch in "\u2028\u2029" for ch in text):
        return json.dumps(text)[1:-1]
    return text


def render_card(action: dict[str, Any]) -> str:
    """The card's text, written by the gate from the structured action (spec 11.3 step 3)."""
    lines = [
        f"{_one_line(action['requested_by'])} asks to run {_one_line(action['tool'])}",
        f"Workspace: {_one_line(action['workspace'])} ({_one_line(action['data_class'])})",
    ]
    if action.get("principal"):
        lines.append(f"On behalf of: {_one_line(action['principal'])}")
    lines.append("Exact action: " + json.dumps(action["args"], sort_keys=True))
    if action.get("description"):
        lines.append(f'The agent says: "{_one_line(action["description"])}"')
    return "\n".join(lines)


class ApprovalDesk:
    """Approvals over `gate.db`. The caller serializes access and consumes proofs."""

    def __init__(self, db: sqlite3.Connection, clock: Callable[[], float]) -> None:
        """Keep state in `db`."""
        self._db = db
        self._clock = clock

    def check(self, action: dict[str, Any]) -> str:
        """Refuse a malformed action or one denied before, without writing; return its hash.

        Args:
            action: The structured action.

        Returns:
            The action's hash.

        Raises:
            ApprovalError: Malformed, or the same action was denied for this task before.
        """
        missing = [f for f in REQUIRED_FIELDS if f not in action]
        if missing or action["class"] not in EXPIRY_SECONDS:
            raise ApprovalError("bad_request", f"Missing or bad fields: {missing or ['class']}")
        digest = action_hash(action)
        denied = self._db.execute(
            "SELECT 1 FROM approvals WHERE task_id = ? AND action_sha256 = ? AND status = 'denied'",
            (str(action["task_id"]), digest),
        ).fetchone()
        if denied:
            raise ApprovalError("denied_before", "This exact action was already denied.")
        return digest

    def request(
        self, action: dict[str, Any], *, counted: bool = True, held_until: float | None = None
    ) -> dict[str, Any]:
        """Record a request and return its card.

        Args:
            action: The structured action (`REQUIRED_FIELDS`, plus optional `principal`,
                `work_item` and `description`).
            counted: False for the second and later items of one batch card, which counts once
                toward ``MAX_REQUESTS_PER_HOUR``.
            held_until: When quiet hours deliver the card; its expiry starts then (11.8).

        Returns:
            `{"id", "action_sha256", "card", "expires_at", "held_until"}`.

        Raises:
            ApprovalError: Malformed; the task is over its request limit (and is now cancelled);
                or the same action was denied for this task before.
        """  # noqa: DOC502 check raises the malformed and denied-before refusals
        digest = self.check(action)
        now = self._clock()
        task = str(action["task_id"])
        if counted:
            self._limit(task, now)
        approval_id = "ap_" + secrets.token_hex(8)
        card = render_card(action)
        starts = max(now, held_until) if held_until is not None else now
        expires_at = starts + EXPIRY_SECONDS[action["class"]]
        self._db.execute(
            "INSERT INTO approvals (id, class, data_class, principal, task_id, action_json, "
            "action_sha256, requested_by, rendered_card, status, requested_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (
                approval_id,
                action["class"],
                action["data_class"],
                action.get("principal"),
                task,
                json.dumps(action, sort_keys=True),
                digest,
                action["requested_by"],
                card,
                now,
                expires_at,
            ),
        )
        held = starts if starts > now else None
        return {
            "id": approval_id,
            "action_sha256": digest,
            "card": card,
            "expires_at": expires_at,
            "held_until": held,
        }

    def _limit(self, task: str, now: float) -> None:
        self._db.execute("DELETE FROM request_log WHERE at < ?", (now - 3600,))
        self._db.execute("INSERT INTO request_log VALUES (?, ?)", (task, now))
        (count,) = self._db.execute(
            "SELECT COUNT(*) FROM request_log WHERE task_id = ?", (task,)
        ).fetchone()
        if count > MAX_REQUESTS_PER_HOUR:
            self._db.execute(
                "UPDATE approvals SET status = 'cancelled' "
                "WHERE task_id = ? AND status = 'pending'",
                (task,),
            )
            raise ApprovalError(
                "task_cancelled", "Too many approval requests in an hour; the task is cancelled."
            )

    def get(self, approval_id: str) -> sqlite3.Row:
        """One approval, after expiring it if its time is up.

        Args:
            approval_id: The approval card.

        Returns:
            The approval's row.

        Raises:
            ApprovalError: No such approval.
        """
        self.expire()
        row: sqlite3.Row | None = self._db.execute(
            "SELECT * FROM approvals WHERE id = ?", (approval_id,)
        ).fetchone()
        if row is None:
            raise ApprovalError("not_found", "That approval no longer exists.")
        return row

    def pending(self) -> list[sqlite3.Row]:
        """Every pending approval, oldest first."""
        self.expire()
        return self._db.execute(
            "SELECT * FROM approvals WHERE status = 'pending' ORDER BY requested_at"
        ).fetchall()

    def expire(self) -> None:
        """Expire pending cards past their time and lapse approvals past their window."""
        now = self._clock()
        self._db.execute(
            "UPDATE approvals SET status = 'expired' WHERE status = 'pending' AND expires_at <= ?",
            (now,),
        )
        self._db.execute(
            "UPDATE approvals SET status = 'lapsed', token_hash = NULL "
            "WHERE status = 'approved' AND decided_at + ? <= ?",
            (EXECUTE_WINDOW, now),
        )

    def decide(self, approval_id: str, approve: bool, actor: str, via: str) -> str | None:
        """Record a decision whose proof the gate has already checked.

        Args:
            approval_id: The card.
            approve: True to approve, False to deny.
            actor: Who decided.
            via: `decided_via`: control_center, passkey, discord, discord_totp or cli.

        Returns:
            The single-use token when approved; None when denied.

        Raises:
            ApprovalError: Not pending (decided, expired or cancelled).
        """
        row = self.get(approval_id)
        if row["status"] != "pending":
            raise ApprovalError("not_pending", f"This card is already {row['status']}.")
        token = secrets.token_urlsafe(32) if approve else None
        self._db.execute(
            "UPDATE approvals SET status = ?, decided_by = ?, decided_via = ?, decided_at = ?, "
            "token_hash = ? WHERE id = ?",
            (
                "approved" if approve else "denied",
                actor,
                via,
                self._clock(),
                token_hash(token) if token else None,
                approval_id,
            ),
        )
        return token

    def undo(self, approval_id: str) -> None:
        """Return a decision to pending inside the undo window; its token stops working.

        Args:
            approval_id: The approval card.

        Raises:
            ApprovalError: Not decided, or the window has passed.
        """
        row = self.get(approval_id)
        if row["status"] not in ("approved", "denied") or row["decided_at"] is None:
            raise ApprovalError("not_decided", "There is no decision to undo.")
        if self._clock() > row["decided_at"] + UNDO_SECONDS:
            raise ApprovalError("too_late", "Too late to undo: the action may have run.")
        self._db.execute(
            "UPDATE approvals SET status = 'pending', decided_by = NULL, decided_via = NULL, "
            "decided_at = NULL, token_hash = NULL WHERE id = ?",
            (approval_id,),
        )

    def redeem(self, approval_id: str, token: str, action: dict[str, Any]) -> None:
        """Spend a token on the action about to run (spec 11.3 step 7).

        Args:
            approval_id: The approval card.
            token: The single-use token from the approval.
            action: The structured action.

        Raises:
            ApprovalError: Wrong or used token, lapsed, still inside the undo hold, or the action
                differs from the approved one.
        """
        row = self.get(approval_id)
        if row["status"] == "used":
            raise ApprovalError("used", "This approval was already used.")
        if row["status"] != "approved" or row["token_hash"] is None:
            raise ApprovalError("not_approved", f"This approval is {row['status']}.")
        if not secrets.compare_digest(row["token_hash"], token_hash(token)):
            raise ApprovalError("bad_token", "That token does not belong to this approval.")
        if action_hash(action) != row["action_sha256"]:
            raise ApprovalError("changed", "The action differs from the one approved.")
        now = self._clock()
        if now < row["decided_at"] + UNDO_SECONDS:
            raise ApprovalError("held", "The approval is still inside its undo window.")
        self._db.execute(
            "UPDATE approvals SET status = 'used', used_at = ?, token_hash = NULL WHERE id = ?",
            (now, approval_id),
        )


def held_until(row: sqlite3.Row | dict[str, Any]) -> float | None:
    """When quiet hours deliver a stored card, or None if it was delivered when raised (11.8).

    Args:
        row: An ``approvals`` row (``class``, ``requested_at``, ``expires_at``).

    Returns:
        The delivery time, or None.
    """
    starts = float(row["expires_at"]) - EXPIRY_SECONDS[str(row["class"])]
    return starts if starts > float(row["requested_at"]) else None
