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

from aiplatform.personal.exposure import format_cents
from aiplatform.personal.figures import BudgetLine, Figure, budget_vs_actual, net_worth
from aiplatform.personal.rent import RentStatement, rent_statement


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
    first, last = f"{month}-01", month_end(month)
    accounts = conn.execute(
        "SELECT id, institution, last4 FROM accounts WHERE principal = ? ORDER BY id",
        (principal,),
    ).fetchall()
    missing = []
    for acct in accounts:
        moved = conn.execute(
            "SELECT 1 FROM transactions WHERE account_id = ? AND date BETWEEN ? AND ? "
            "UNION ALL SELECT 1 FROM balances WHERE account_id = ? AND as_of BETWEEN ? AND ? "
            "LIMIT 1",
            (acct["id"], first, last, acct["id"], first, last),
        ).fetchone()
        if moved is None:
            newest = conn.execute(
                "SELECT max(imported) FROM import_batches WHERE account_id = ?", (acct["id"],)
            ).fetchone()[0]
            missing.append(MissingStatement(acct["id"], acct["institution"], acct["last4"], newest))
    uncategorized = conn.execute(
        "SELECT count(*) FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "WHERE a.principal = ? AND t.date BETWEEN ? AND ? AND t.category IS NULL "
        "AND t.inter_principal_link IS NULL",
        (principal, first, last),
    ).fetchone()[0]
    leases = conn.execute(
        "SELECT id FROM leases WHERE principal = ? AND start <= ? "
        'AND ("end" IS NULL OR "end" >= ?) ORDER BY id',
        (principal, last, first),
    ).fetchall()
    plan = budgets_for(conn, principal, month) if budget is None else budget
    return MonthlyClose(
        principal=principal,
        month=month,
        missing_statements=tuple(missing),
        uncategorized=int(uncategorized),
        budget=tuple(budget_vs_actual(conn, principal, month, plan)),
        net_worth=net_worth(conn, principal, last),
        rent=tuple(rent_statement(conn, row["id"], month) for row in leases),
    )


def _one_line(text: str) -> str:
    """``text`` with every run of whitespace, newlines included, made one space."""
    return " ".join(text.split())


def render(close: MonthlyClose, principal_name: str) -> str:
    """The close as Markdown for the Finance page and the restricted brief folder.

    Free text (names, institutions, categories, lease ids) is made one line first, so no value
    can start a heading or split a row. Layout, in order, each section always present:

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
    lines: list[str] = []

    # Heading
    lines.append(f"# Monthly close, {close.month}, {_one_line(principal_name)}")

    # Statements
    lines.append("## Statements")
    if close.missing_statements:
        for ms in close.missing_statements:
            last4_part = f" ••{ms.last4}" if ms.last4 else ""
            last_import = ms.last_imported if ms.last_imported else "never"
            lines.append(
                f"- {_one_line(ms.institution)}{last4_part}: no statement yet "
                f"(last import {last_import})"
            )
    else:
        lines.append("All statements are in.")

    # Categorize
    lines.append("## Categorize")
    n = close.uncategorized
    if n == 0:
        lines.append("Everything is categorized.")
    elif n == 1:
        lines.append("1 transaction needs a category.")
    else:
        lines.append(f"{n} transactions need a category.")

    # Budget
    lines.append("## Budget")
    if not close.budget:
        lines.append("No budget set.")
    else:
        lines.append("| Category | Budget | Actual | Left |")
        lines.append("| --- | --- | --- | --- |")
        for bl in close.budget:
            cat = _one_line(bl.category).replace("|", r"\|")
            budget_str = format_cents(bl.budget_cents)
            actual_str = format_cents(bl.actual.cents)
            left_str = format_cents(bl.remaining_cents)
            lines.append(f"| {cat} | {budget_str} | {actual_str} | {left_str} |")

    # Net worth
    lines.append("## Net worth")
    nw = close.net_worth
    month_end_date = month_end(close.month)
    n_accounts = len(nw.sources)
    account_word = "account" if n_accounts == 1 else "accounts"
    lines.append(f"{format_cents(nw.cents)} on {month_end_date}, from {n_accounts} {account_word}.")

    # Rent
    lines.append("## Rent")
    if close.rent:
        for rs in close.rent:
            lines.append(
                f"- Lease {_one_line(rs.lease_id)}: charged {format_cents(rs.charged.cents)}, "
                f"paid {format_cents(rs.paid.cents)}, balance {format_cents(rs.balance.cents)}"
            )
    else:
        lines.append("No leases.")

    return "\n".join(lines) + "\n"
