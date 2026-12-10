"""Bill matching: a bill case closes itself when its payment is imported (spec 20.9, 25.2).

Phase 10, decision 232. A bill is a ``cases`` row in domain ``finance`` with an
``expected_amount`` (dollars, as the internal schema stores it) and usually a ``due`` date. An
imported payment matches when it is on an account of the bill's principal and moves exactly the
expected amount out. Unmatched bills stay open; the daily brief keeps listing them.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import NoReturn

from aiplatform.personal.store import Records

WINDOW_DAYS = 15
"""How far a payment's date may be from the bill's due date, either way."""


def _not_written() -> NoReturn:
    """Stand in for a body a queued local-agent task writes (p8); delete once written.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError("written by queue task p8")


@dataclass(frozen=True)
class BillResult:
    """What one `match_bills` run did."""

    matched: tuple[tuple[str, str], ...]
    still_open: tuple[str, ...]


def expected_cents(expected_amount: float) -> int:
    """A case's ``expected_amount`` in dollars as integer cents, rounded half away from zero."""
    exact = Decimal(str(expected_amount)).scaleb(2).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return int(exact)


def match_bills(records: Records, *, actor: str) -> BillResult:
    """Match every open bill to one imported payment and close it.

    Open bills: ``cases`` with ``domain = 'finance'``, ``expected_amount IS NOT NULL`` and
    ``status NOT IN ('done', 'cancelled')``, in ``(due, id)`` order with NULL ``due`` last.
    For each, candidates are ``transactions`` with ``matched_case_id IS NULL``,
    ``inter_principal_link IS NULL``, an account whose principal is the case's, and
    ``amount_cents == -expected_cents(expected_amount)``; when the case has a ``due``, only
    dates within ``WINDOW_DAYS`` of it. Pick the candidate with the smallest absolute date
    difference from ``due`` (or the earliest date when no ``due``), then the smaller ``id``.
    A transaction matched to an earlier bill in this run is no longer a candidate.

    For a match, in one ``records.transaction()``: ``records.update("transactions", txn,
    {"matched_case_id": case}, actor=actor)`` and ``records.update("cases", case, {"status":
    "done", "updated": records.now()}, actor=actor)``. ``still_open`` lists the open
    bills with no match, in the same order.

    Args:
        records: ``Records`` over the restricted store.
        actor: Who matches.

    Returns:
        The ``(case_id, transaction_id)`` pairs matched and the bills still open.
    """
    _ = (records, actor)
    _not_written()
