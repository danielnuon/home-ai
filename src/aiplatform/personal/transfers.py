"""Money between principals: find and label inter-principal transfers (spec 20.4; decision 232).

When the Owner pays a parent's bill or moves money to a parent's account, the money leaves one
principal's account and arrives in another's. Both sides are labeled by pointing each one's
``inter_principal_link`` at the other, so neither budget counts it as ordinary spending or
income (``figures``). The database refuses a link between two transactions of the same
principal or with amounts that are not exact opposites (``schema._R2`` trigger).

`own_moves` finds money between two accounts of the same principal, which is no spending either.
"""

import re
import sqlite3
from datetime import date, timedelta

from aiplatform.personal.store import Records


def find_pairs(conn: sqlite3.Connection, *, window_days: int = 3) -> list[tuple[str, str]]:
    """Candidate transfers as ``(out_id, in_id)`` pairs, not yet written.

    A pair is an unlinked transaction with ``amount_cents < 0`` and an unlinked one with
    ``amount_cents`` equal to its negation, on accounts of different principals, whose dates
    are at most ``window_days`` apart (either order). Each transaction appears in at most one
    pair. Greedy order: outgoing transactions by ``(date, id)``; for each, the incoming
    candidate with the smallest absolute date difference, ties broken by smaller ``id``, among
    those not already paired.

    Args:
        conn: The restricted store.
        window_days: Largest date difference, in days.

    Returns:
        The pairs in the order found.
    """
    rows = conn.execute(
        "SELECT t.id, t.date, t.amount_cents, a.principal FROM transactions t"
        " JOIN accounts a ON a.id = t.account_id WHERE t.inter_principal_link IS NULL"
        " ORDER BY t.date, t.id"
    ).fetchall()
    outgoing = [r for r in rows if r[2] < 0]
    incoming = [r for r in rows if r[2] > 0]
    paired: set[str] = set()
    pairs: list[tuple[str, str]] = []
    for out_id, out_date, out_cents, out_principal in outgoing:
        day = date.fromisoformat(out_date)
        best: tuple[int, str] | None = None
        for in_id, in_date, in_cents, in_principal in incoming:
            if in_id in paired or in_cents != -out_cents or in_principal == out_principal:
                continue
            gap = abs((date.fromisoformat(in_date) - day).days)
            if gap <= window_days and (best is None or (gap, in_id) < best):
                best = (gap, in_id)
        if best is not None:
            paired.add(best[1])
            pairs.append((out_id, best[1]))
    return pairs


def link_pair(records: Records, out_id: str, in_id: str, *, actor: str) -> None:
    """Label both sides in one ``records.transaction()``: two ``records.update`` calls.

    The first sets ``out_id``'s ``inter_principal_link`` to ``in_id``, the second the reverse.
    The database refuses a bad pair (``sqlite3.IntegrityError``) and the transaction rolls back
    so neither side stays linked.

    Args:
        records: ``Records`` over the restricted store.
        out_id: The money-out transaction.
        in_id: The money-in transaction.
        actor: Who labels.
    """
    with records.transaction():
        records.update("transactions", out_id, {"inter_principal_link": in_id}, actor=actor)
        records.update("transactions", in_id, {"inter_principal_link": out_id}, actor=actor)


def label_transfers(records: Records, *, actor: str, window_days: int = 3) -> list[tuple[str, str]]:
    """`find_pairs` then `link_pair` for each; returns the pairs linked."""
    pairs = find_pairs(records.conn, window_days=window_days)
    for out_id, in_id in pairs:
        link_pair(records, out_id, in_id, actor=actor)
    return pairs


OWN_WINDOW_DAYS = 5
"""How far apart the two sides of a move between one person's accounts may be."""

_MOVE_WORDS = re.compile(
    r"\b(?:ach|autopay|deposit|payment|pmt|pymt|thank you|transfer|trnsfr|xfer)\b", re.IGNORECASE
)
_ONE_OF_OWN = (
    "SELECT t.id, t.date, t.amount_cents, t.payee, t.account_id, a.type FROM transactions t "
    "JOIN accounts a ON a.id = t.account_id WHERE a.principal = ? AND t.date BETWEEN ? AND ? "
    "AND t.inter_principal_link IS NULL AND (t.category IS NULL OR UPPER(t.category) = 'TRANSFER') "
    "ORDER BY t.date, t.id"
)


def own_moves(conn: sqlite3.Connection, principal: str, first: str, last: str) -> frozenset[str]:
    """The ids of both sides of each move between two of ``principal``'s own accounts.

    Paying off an imported card is the usual one: its purchases already are the spending. An
    equal amount alone is no proof, so a pair must also be free of another category, arrive on a
    credit card or be worded as a move, not go to a loan (paying that off is spending), and not
    be a refund (money back on an account that paid the same amount in the 90 days before).
    Nothing is written. Every pair is returned in full, so a caller can show what it left out.

    Args:
        conn: The restricted store (row factory ``sqlite3.Row``).
        principal: Whose accounts.
        first: ``YYYY-MM-DD``; sides from `OWN_WINDOW_DAYS` before it are paired too.
        last: ``YYYY-MM-DD``; the same after it.

    Returns:
        Transaction ids; each is in at most one pair, the nearest in days, then the smaller id.
    """
    start = date.fromisoformat(first) - timedelta(days=OWN_WINDOW_DAYS)
    end = date.fromisoformat(last) + timedelta(days=OWN_WINDOW_DAYS)
    rows = conn.execute(_ONE_OF_OWN, (principal, start.isoformat(), end.isoformat())).fetchall()
    arrived = [r for r in rows if r["amount_cents"] > 0 and not _is_refund(conn, r)]
    found: set[str] = set()
    for out in (r for r in rows if r["amount_cents"] < 0):
        sides = [r for r in arrived if r["id"] not in found and _is_move(out, r)]
        if sides:
            nearest = min(sides, key=lambda side: (_days_apart(out, side), side["id"]))
            found |= {out["id"], nearest["id"]}
    return frozenset(found)


def _days_apart(one: sqlite3.Row, other: sqlite3.Row) -> int:
    """Whole days between two rows; dates the calendar doesn't have are far apart."""
    try:
        return abs((date.fromisoformat(one["date"]) - date.fromisoformat(other["date"])).days)
    except ValueError:
        return OWN_WINDOW_DAYS + 1


def _is_move(out: sqlite3.Row, into: sqlite3.Row) -> bool:
    """Whether money out of one account and into another is the same money (`own_moves`)."""
    return (
        out["amount_cents"] == -into["amount_cents"]
        and out["account_id"] != into["account_id"]
        and into["type"] != "loan"
        and _days_apart(out, into) <= OWN_WINDOW_DAYS
        and (
            into["type"] == "credit" or any(_MOVE_WORDS.search(row["payee"]) for row in (out, into))
        )
    )


def _is_refund(conn: sqlite3.Connection, row: sqlite3.Row) -> bool:
    """Whether the account paid this very amount in the 90 days before."""
    found = conn.execute(
        "SELECT 1 FROM transactions WHERE account_id = ? AND amount_cents = ? "
        "AND date BETWEEN date(?, '-90 days') AND ? LIMIT 1",
        (row["account_id"], -row["amount_cents"], row["date"], row["date"]),
    ).fetchone()
    return found is not None
