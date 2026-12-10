"""Money between principals: find and label inter-principal transfers (spec 20.4; decision 232).

When the Owner pays a parent's bill or moves money to a parent's account, the money leaves one
principal's account and arrives in another's. Both sides are labeled by pointing each one's
``inter_principal_link`` at the other, so neither budget counts it as ordinary spending or
income (``figures``). The database refuses a link between two transactions of the same
principal or with amounts that are not exact opposites (``schema._R2`` trigger).
"""

import sqlite3
from typing import NoReturn

from aiplatform.personal.store import Records


def _not_written() -> NoReturn:
    """Stand in for a body a queued local-agent task writes (p7); delete once written.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError("written by queue task p7")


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
    _ = (conn, window_days)
    _not_written()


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
    _ = (records, out_id, in_id, actor)
    _not_written()


def label_transfers(records: Records, *, actor: str, window_days: int = 3) -> list[tuple[str, str]]:
    """`find_pairs` then `link_pair` for each; returns the pairs linked."""
    pairs = find_pairs(records.conn, window_days=window_days)
    for out_id, in_id in pairs:
        link_pair(records, out_id, in_id, actor=actor)
    return pairs
