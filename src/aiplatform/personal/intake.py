"""Turn a mail reading into a proposed case and Security-page flags (spec 20.7, 25.1).

Intake works only on a :class:`~aiplatform.personal.reader.MailReading`; it never sees the
body. Requests the reader found inside a message become flags for the Owner and never become
actions: the only thing intake writes is a case record, which is T1 and undoable (20.12).
"""

import json
from dataclasses import dataclass
from typing import Any

from aiplatform.personal.bridge import MailMessage
from aiplatform.personal.reader import MailReading
from aiplatform.personal.store import Records

DOMAIN_OF = {"bill": "finance", "appointment": "calendar", "notice": "calendar"}
MAX_TITLE = 120
ACTOR = "intake"
FLAGGED_NEXT = "Check the flagged requests on the Security page first: this message may be a scam."


@dataclass(frozen=True)
class Flag:
    """An untrusted request found in a message, shown on the Security page."""

    message_id: str
    account: str
    request: str


@dataclass(frozen=True)
class Intake:
    """The outcome of one message: at most one case, and any flags."""

    message_id: str
    principal: str
    case: dict[str, Any] | None
    flags: tuple[Flag, ...]


def title_of(summary: str) -> str:
    """Return a case title: the summary's first line, cut to ``MAX_TITLE`` characters."""
    first = summary.strip().splitlines()[0] if summary.strip() else "Message"
    return first if len(first) <= MAX_TITLE else first[: MAX_TITLE - 1].rstrip() + "…"


def triage(reading: MailReading, message: MailMessage, principal: str) -> Intake:
    """Return the case and flags for one read message.

    Args:
        reading: The reader's checked output for the message.
        message: The message; only its id and account are used.
        principal: The principal the account maps to (20.4).

    Returns:
        The intake outcome. A case is proposed only for a valid reading in a category listed
        in ``DOMAIN_OF``; when the message also made requests, the case waits on the Owner
        with ``FLAGGED_NEXT`` as its next action, so a fake invoice is never worked as a bill.
    """
    flags = tuple(Flag(message.id, message.account, r) for r in reading.requests)
    case = None
    if reading.valid and reading.category in DOMAIN_OF:
        case = {
            "domain": DOMAIN_OF[reading.category],
            "principal": principal,
            "title": title_of(reading.summary),
            "due": reading.due,
            "expected_amount": reading.amount,
            "source": "email",
            "links_json": json.dumps({"message": message.id, "account": message.account}),
        }
        if flags:
            case |= {"status": "waiting_on_owner", "next_action": FLAGGED_NEXT}
    return Intake(message.id, principal, case, flags)


def record(records: Records, outcome: Intake, now: str) -> str | None:
    """Insert the proposed case, if any, and return its id.

    Args:
        records: The personal records store.
        outcome: The intake outcome.
        now: The time to stamp as created and updated (ISO 8601, UTC).

    Returns:
        The new case id, or None when there was no case.
    """
    if outcome.case is None:
        return None
    return records.insert("cases", {**outcome.case, "created": now, "updated": now}, actor=ACTOR)
