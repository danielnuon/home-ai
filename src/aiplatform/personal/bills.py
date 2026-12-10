"""Bill matching: a bill case closes itself when its payment is imported (spec 20.9, 25.2).

Phase 10, decision 232. A bill is a ``cases`` row in domain ``finance`` with an
``expected_amount`` (dollars, as the internal schema stores it) and usually a ``due`` date. An
imported payment matches when it is on an account of the bill's principal and moves exactly the
expected amount out. Unmatched bills stay open; the daily brief keeps listing them.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from aiplatform.personal.store import Records

WINDOW_DAYS = 15
"""How far a payment's date may be from the bill's due date, either way."""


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
    conn = records.conn

    # Open bills ordered by (due, id) with NULL due last
    bills = conn.execute(
        """SELECT id, principal, expected_amount, due
           FROM cases
           WHERE domain = 'finance'
             AND expected_amount IS NOT NULL
             AND status NOT IN ('done', 'cancelled')
           ORDER BY due IS NULL, due, id"""
    ).fetchall()

    matched: list[tuple[str, str]] = []
    used_txns: set[str] = set()
    still_open: list[str] = []

    for bill_row in bills:
        case_id, principal, expected_amount, due = bill_row
        target_cents = -expected_cents(expected_amount)

        # Build date filter for candidates
        if due is not None:
            due_dt = datetime.fromisoformat(due.replace("Z", "+00:00")).replace(tzinfo=None)
            window_start = (due_dt - timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
            window_end = (due_dt + timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
            date_filter = "AND t.date >= ? AND t.date <= ?"
            date_params: list[str] = [window_start, window_end]
        else:
            date_filter = ""
            date_params = []

        # Find candidate transactions
        candidates = conn.execute(
            f"""SELECT t.id, t.date, t.amount_cents
               FROM transactions t
               JOIN accounts a ON a.id = t.account_id
               WHERE t.matched_case_id IS NULL
                 AND t.inter_principal_link IS NULL
                 AND a.principal = ?
                 AND t.amount_cents = ?
                 {date_filter}
               ORDER BY t.date, t.id""",
            [principal, target_cents, *date_params],
        ).fetchall()

        if not candidates:
            still_open.append(case_id)
            continue

        # Pick best candidate: smallest abs date diff from due, then smallest id
        best = None
        for txn_id, txn_date, _ in candidates:
            if txn_id in used_txns:
                continue
            if due is not None:
                txn_dt = datetime.fromisoformat(txn_date.replace("Z", "+00:00")).replace(
                    tzinfo=None
                )
                diff = abs((txn_dt - due_dt).days)
            # no due: earliest date wins (already ordered by date, id)
            elif best is None:
                best = (txn_date, txn_id)
                break
            if best is None or diff < best[0] or (diff == best[0] and txn_id < best[1]):
                best = (diff, txn_id)

        if best is None:
            still_open.append(case_id)
            continue

        txn_id = best[1]
        used_txns.add(txn_id)

        with records.transaction():
            records.update("transactions", txn_id, {"matched_case_id": case_id}, actor=actor)
            records.update(
                "cases", case_id, {"status": "done", "updated": records.now()}, actor=actor
            )

        matched.append((case_id, txn_id))

    return BillResult(
        matched=tuple(matched),
        still_open=tuple(still_open),
    )
