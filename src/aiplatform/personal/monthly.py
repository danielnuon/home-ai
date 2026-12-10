"""Monthly close for one principal (spec 20.9, 20.13; decision 233).

On the 1st, for each principal: did every account get its statement, what is still
uncategorized, budget against actual, the net worth snapshot, and each lease's rent statement.
Every amount is a ``figures.Figure`` computed in code, with its source rows. ``collect`` reads
the restricted store only; ``render`` makes the Markdown; the scheduler job that files
``monthly-<principal>-<month>.json/.md`` and the reminder for missing statements come later.

No mixing (20.4): a close is for one principal. A household view is built by the caller from
several closes and shows each principal's share.
"""

import datetime as dt
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from typing import NoReturn

from aiplatform.personal.figures import BudgetLine, Figure
from aiplatform.personal.rent import RentStatement


def _not_written() -> NoReturn:
    """Stand in for a body a queued local-agent task writes (mc1, mc2); delete once written.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError("written by queue tasks mc1 and mc2")


@dataclass(frozen=True)
class MissingStatement:
    """An account of the principal with no import batch for the month.

    Attributes:
        account_id: The account.
        institution: Its institution, for the line the Owner reads.
        last4: Its last four digits, or None.
        last_imported: The newest ``import_batches.imported`` for the account, or None.
    """

    account_id: str
    institution: str
    last4: str | None
    last_imported: str | None


@dataclass(frozen=True)
class MonthlyClose:
    """One principal's close for one month.

    Attributes:
        principal: Whose close.
        month: ``YYYY-MM`` closed.
        missing_statements: Accounts of the principal (any domain in this file) with no
            transaction dated in the month and no ``balances`` row dated in the month, by
            ``account_id``. A quiet account with a CSV export (no balance) is listed too; the
            line reads "no statement yet", which is true.
        uncategorized: Count of the principal's transactions in the month with NULL category
            and no inter-principal link.
        budget: ``figures.budget_vs_actual`` with the month's budgets.
        net_worth: ``figures.net_worth`` on the month's last day.
        rent: One ``rent.rent_statement`` through the month per lease of the principal that
            overlaps the month (``start`` on or before its last day, and ``end`` NULL or on or
            after its first day), by lease id.
    """

    principal: str
    month: str
    missing_statements: tuple[MissingStatement, ...]
    uncategorized: int
    budget: tuple[BudgetLine, ...]
    net_worth: Figure
    rent: tuple[RentStatement, ...]


def month_end(month: str) -> str:
    """The last day of ``month`` (``YYYY-MM``) as ``YYYY-MM-DD``."""
    year, mon = int(month[:4]), int(month[5:7])
    nxt_year, nxt_mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return (dt.date(nxt_year, nxt_mon, 1) - dt.timedelta(days=1)).isoformat()


def budgets_for(conn: sqlite3.Connection, principal: str, month: str) -> dict[str, int]:
    """Category to budgeted cents for ``month`` (see ``schema._R3``).

    For each category, the ``budgets`` row of ``principal`` with ``start_month <= month`` and
    (``end_month IS NULL`` or ``end_month >= month``) and the latest ``start_month``.

    Args:
        conn: The restricted store.
        principal: Whose budgets.
        month: ``YYYY-MM``.

    Returns:
        The month's budget per category; categories with no covering row are absent.
    """
    rows = conn.execute(
        """
        SELECT category, cents
        FROM budgets
        WHERE principal = ?
          AND start_month <= ?
          AND (end_month IS NULL OR end_month >= ?)
        ORDER BY category, start_month DESC
        """,
        (principal, month, month),
    ).fetchall()
    result: dict[str, int] = {}
    for row in rows:
        cat = row["category"]
        if cat not in result:
            result[cat] = row["cents"]
    return result


def collect(
    conn: sqlite3.Connection, principal: str, month: str, *, budget: Mapping[str, int] | None = None
) -> MonthlyClose:
    """Build the close as ``MonthlyClose`` documents each field.

    ``budget`` defaults to ``budgets_for(conn, principal, month)``. Lists are sorted by
    ``account_id`` and lease id. Uses ``figures.budget_vs_actual``, ``figures.net_worth`` and
    ``rent.rent_statement``; adds no money of its own.

    Args:
        conn: The restricted store (row factory ``sqlite3.Row``).
        principal: Whose close.
        month: ``YYYY-MM``.
        budget: Override the stored budgets (tests and what-if).

    Returns:
        The close.
    """
    _ = (conn, principal, month, budget)
    _not_written()


def render(close: MonthlyClose, principal_name: str) -> str:
    """The close as Markdown for the Finance page and the restricted brief folder.

    Layout, in order, each section always present:

    - ``# Monthly close, <month>, <principal_name>``
    - ``## Statements``: one line per missing statement,
      ``- <institution> ••<last4>: no statement yet (last import <date or never>)`` (without
      `` ••<last4>`` when it is None), or ``All statements are in.``
    - ``## Categorize``: ``<n> transactions need a category.``, ``1 transaction needs a
      category.`` or ``Everything is categorized.``
    - ``## Budget``: a table ``| Category | Budget | Actual | Left |`` with
      ``exposure.format_cents`` amounts (a pipe in a category gets a backslash before it), or
      ``No budget set.`` when there are no lines.
    - ``## Net worth``: ``<amount> on <date>, from <n> accounts.`` (``1 account`` when one),
      ``n`` being the number of the figure's sources.
    - ``## Rent``: one line per lease, ``- Lease <id>: charged <a>, paid <b>, balance <c>``,
      or ``No leases.``

    Args:
        close: The close.
        principal_name: The principal's display name.

    Returns:
        The Markdown, ending with one newline.
    """
    _ = (close, principal_name)
    _not_written()
