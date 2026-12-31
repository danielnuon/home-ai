"""Payment candidate identification for bills.

Provides frozen data classes for bill and payment rows plus a pure-computation
helper that returns every plausible payment for a bill without choosing a match.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from aiplatform.personal.bills import WINDOW_DAYS


@dataclass(frozen=True)
class BillDue:
    """An immutable bill row with its due date."""

    principal: str
    cents: int
    due: date | None


@dataclass(frozen=True)
class Payment:
    """An immutable payment row."""

    id: str
    principal: str
    cents: int
    day: date
    matched: bool
    linked: bool


def candidate_ids(bill: BillDue, payments: Iterable[Payment]) -> tuple[str, ...]:
    """Return every plausible payment id for *bill*.

    The bill must have a strictly positive *cents* value and a non-empty
    *principal*; otherwise an empty tuple is returned.

    Candidates share the bill's principal, have the opposite exact integer
    amount (i.e. ``-bill.cents``), are neither matched nor linked, and (when
    the bill has a due date) fall within ``WINDOW_DAYS`` of that date.
    Results are ordered by absolute day-gap then by id, or by payment day
    then id when no due date is present.

    Args:
        bill: The validated bill row.
        payments: Iterable of already-authorised payment rows.

    Returns:
        A tuple of payment ids, ordered as described above.

    Raises:
        ValueError: If any payment id appears more than once in *payments*.
    """
    if not bill.principal or bill.cents <= 0:
        return ()

    target_cents = -bill.cents
    seen_ids: set[str] = set()
    dupes: set[str] = set()

    valid: list[Payment] = []
    for pay in payments:
        if pay.id in seen_ids:
            dupes.add(pay.id)
        seen_ids.add(pay.id)
        if (
            pay.principal == bill.principal
            and pay.cents == target_cents
            and not pay.matched
            and not pay.linked
        ):
            valid.append(pay)

    if dupes:
        raise ValueError(f"Duplicate payment id(s): {sorted(dupes)}")

    due = bill.due
    if due is not None:
        valid = [p for p in valid if abs((p.day - due).days) <= WINDOW_DAYS]
        valid.sort(key=lambda p: (abs((p.day - due).days), p.id))
    else:
        valid.sort(key=lambda p: (p.day, p.id))

    return tuple(p.id for p in valid)
