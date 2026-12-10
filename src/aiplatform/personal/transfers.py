"""Money between principals: find and label inter-principal transfers (spec 20.4; decision 232).

When the Owner pays a parent's bill or moves money to a parent's account, the money leaves one
principal's account and arrives in another's. Both sides are labeled by pointing each one's
``inter_principal_link`` at the other, so neither budget counts it as ordinary spending or
income (``figures``). The database refuses a link between two transactions of the same
principal or with amounts that are not exact opposites (``schema._R2`` trigger).
"""

import sqlite3
from datetime import date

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
