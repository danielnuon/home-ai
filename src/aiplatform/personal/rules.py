"""Owner corrections become deterministic rules (spec 20.12, 20.4).

When the Owner corrects a case's principal, domain or category, the correction is stored as a
rule keyed by the sender, so the next message from that sender is routed by code rather than by
the model. Rules start unconfirmed and are reviewed in the weekly review.
"""

from dataclasses import dataclass

from aiplatform.personal.store import Records


@dataclass(frozen=True)
class Route:
    """What the rules say about one sender; None where no rule applies."""

    principal: str | None = None
    domain: str | None = None
    category: str | None = None


def sender_key(sender: str) -> str:
    """Return the bare lower-case address in a sender such as ``"Ann <Ann@X.org>"``."""
    raise NotImplementedError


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
        The rule's id.
    """
    raise NotImplementedError


def route_for(records: Records, sender: str) -> Route:
    """Return the route the rules give a sender.

    Args:
        records: The personal records store.
        sender: The message's sender, in any form ``sender_key`` accepts.

    Returns:
        The route.
    """
    raise NotImplementedError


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
    """
    raise NotImplementedError
