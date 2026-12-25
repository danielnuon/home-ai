"""Which accounts have statements for a whole month (spec 20.9).

An import doesn't record the period its file covers, so this goes by the dates of an account's
rows and balances, and takes the careful side: a month is whole only once something is dated on
or after its last day. A card whose statement closes on the 12th therefore leaves the month open
until the next one is imported. A statement skipped in the middle is seen only when the whole
month is empty.
"""

import sqlite3
from dataclasses import dataclass

from aiplatform.personal.finance_view import months_ending
from aiplatform.personal.monthly import month_end

STARTS_BY = 7
"""A first row up to this day of a month still makes that month whole."""

FORGOTTEN_MONTHS = 12
"""An account with nothing for this many months before a month is no longer waited for."""


@dataclass(frozen=True)
class Span:
    """One account and the dates its statements reach.

    Attributes:
        account_id: The account.
        name: ``<institution> ••<last4>``, on one line.
        first: The oldest date of a transaction or balance.
        newest: The newest one.
        last_balance_cents: The newest balance, or None without any.
    """

    account_id: str
    name: str
    first: str
    newest: str
    last_balance_cents: int | None


def spans(conn: sqlite3.Connection, principal: str) -> tuple[Span, ...]:
    """The principal's accounts that have anything imported, by id.

    Args:
        conn: The restricted store (row factory ``sqlite3.Row``).
        principal: Whose accounts.

    Returns:
        One `Span` per account.
    """
    rows = conn.execute(
        "SELECT a.id, a.institution, a.last4, min(d.day) AS first, max(d.day) AS newest, "
        "(SELECT b.balance_cents FROM balances b WHERE b.account_id = a.id "
        " ORDER BY b.as_of DESC LIMIT 1) AS balance "
        "FROM accounts a JOIN (SELECT account_id, date AS day FROM transactions "
        "UNION ALL SELECT account_id, as_of FROM balances) d ON d.account_id = a.id "
        "WHERE a.principal = ? GROUP BY a.id ORDER BY a.id",
        (principal,),
    ).fetchall()
    found = []
    for row in rows:
        digits = f" ••{row['last4']}" if row["last4"] else ""
        name = " ".join(row["institution"].split()) + digits
        found.append(Span(row["id"], name, row["first"], row["newest"], row["balance"]))
    return tuple(found)


def _any(conn: sqlite3.Connection, account_id: str, first: str, last: str, *tables: str) -> bool:
    """Whether the account has a row in one of ``tables`` from ``first`` to ``last``."""
    column = {"transactions": "date", "balances": "as_of"}
    return any(
        conn.execute(
            f"SELECT 1 FROM {table} WHERE account_id = ? "
            f"AND {column[table]} BETWEEN ? AND ? LIMIT 1",
            (account_id, first, last),
        ).fetchone()
        for table in tables
    )


def _is_open(conn: sqlite3.Connection, span: Span, month: str) -> bool:
    """Whether the account's statements may leave out part of ``month``."""
    first, last = f"{month}-01", month_end(month)
    if span.first > last:
        return False
    if span.first > f"{month}-{STARTS_BY:02d}":
        return True
    before = f"{months_ending(month, 3)[0]}-01"
    moved = _any(conn, span.account_id, before, last, "transactions")
    if span.newest >= last:
        return moved and not _any(conn, span.account_id, first, last, "transactions", "balances")
    if span.last_balance_cents == 0 and not moved:
        return False
    return span.newest >= f"{months_ending(month, FORGOTTEN_MONTHS + 1)[0]}-01"


def open_accounts(
    conn: sqlite3.Connection, accounts: tuple[Span, ...], month: str
) -> tuple[Span, ...]:
    """The accounts whose statements may leave out part of ``month``.

    An account is open when its first row comes after day `STARTS_BY` of the month; when nothing
    is dated on or after the month's last day; or when the month is empty between months that
    aren't. Left out are accounts that start later, that have a balance of 0 and no payment in
    this month or the two before, or that have had nothing for `FORGOTTEN_MONTHS` months.

    Args:
        conn: The restricted store.
        accounts: `spans` of one principal.
        month: ``YYYY-MM``.

    Returns:
        Those accounts, in order.
    """
    return tuple(span for span in accounts if _is_open(conn, span, month))
