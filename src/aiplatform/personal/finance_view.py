"""The Finance page's figures for one principal, read from the restricted store (spec 7.2, 20.9).

Phase 10 slice 3 (decision 236). Every amount is integer cents computed here from stored rows,
with its source rows, so Brain can open any figure and show what it adds up (7.2, Finance).
Brain turns cents into whole dollars for display; nothing here rounds. Read-only: nothing here
writes, and no model computes a figure.

No mixing (20.4): one principal per call. Money between principals (``inter_principal_link``)
and transactions filed under ``TRANSFER`` are neither spending nor income.

Figure ids, as Brain sends them back to ask for a figure's rows:

- ``budget-<hex>``: a budget line; ``<hex>`` is the category's UTF-8 bytes in lower-case hex
  (`budget_figure_id`), so any category name makes a URL-safe id.
- ``net-worth``: net worth today.
- ``cash-<YYYY-MM>``: one month's cash flow.
"""

import datetime as dt
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from aiplatform.personal.figures import BudgetLine, Figure, budget_vs_actual, net_worth

TRANSFER = "transfer"
"""The category for money between the principal's own accounts; compared case-insensitively."""

CASH_FLOW_MONTHS = 6
"""How many months the cash-flow chart and the net-worth sparkline cover, ending this month."""

DUE_AFTER_DAYS = 35
"""An account whose newest import is older than this many days is due a statement."""


@dataclass(frozen=True)
class CashFlow:
    """Money in and out for one month.

    Attributes:
        month: ``YYYY-MM``.
        money_in: Sum of the month's positive amounts; ``label`` ``f"Money in {month}"``,
            ``formula`` ``f"sum of {n} payments in"``, sources sorted ``"transactions:<id>"``.
        money_out: Sum of the negated negative amounts (so it is >= 0); ``label``
            ``f"Money out {month}"``, ``formula`` ``f"sum of {n} payments out"``.
    """

    month: str
    money_in: Figure
    money_out: Figure


@dataclass(frozen=True)
class ImportState:
    """Whether one finance account of the principal has its statements.

    Attributes:
        account_id: The account.
        institution: Its institution.
        last4: Its last four digits, or None.
        last_imported: The newest ``import_batches.imported`` of the account, or None.
        last_file: That batch's ``source_file``, or None.
        status: ``"waiting"`` with no import yet; ``"due"`` when the date in ``last_imported``
            (its first 10 characters) is more than ``DUE_AFTER_DAYS`` days before today;
            otherwise ``"current"``.
    """

    account_id: str
    institution: str
    last4: str | None
    last_imported: str | None
    last_file: str | None
    status: Literal["current", "due", "waiting"]


@dataclass(frozen=True)
class FinanceView:
    """The Finance page for one principal on one day.

    Attributes:
        principal: Whose finances.
        month: Today's ``YYYY-MM``.
        day: Today's day of the month.
        days_in_month: Days in today's month.
        budget: ``figures.budget_vs_actual`` for the month.
        net_worth: ``figures.net_worth`` as of today.
        net_worth_spark: Net worth in cents at the end of each of the ``CASH_FLOW_MONTHS``
            months ending this month, oldest first; this month's value is as of today.
        cash_flow: One `CashFlow` per month of the same span, oldest first.
        imports: One `ImportState` per account with ``domain = 'finance'``, sorted by id.
    """

    principal: str
    month: str
    day: int
    days_in_month: int
    budget: tuple[BudgetLine, ...]
    net_worth: Figure
    net_worth_spark: tuple[int, ...]
    cash_flow: tuple[CashFlow, ...]
    imports: tuple[ImportState, ...]


@dataclass(frozen=True)
class SourceLine:
    """One row behind a figure.

    Attributes:
        id: ``"transactions:<id>"`` or ``"balances:<id>"``.
        day: The transaction's ``date`` or the balance's ``as_of``.
        text: The payee, or ``"Balance"``.
        account: ``f"{institution} {last4}"``, or the institution alone without last4.
        cents: The amount as stored (signed), or the balance.
        category: The transaction's category (None if unset); None for balances.
    """

    id: str
    day: str
    text: str
    account: str
    cents: int
    category: str | None


@dataclass(frozen=True)
class FigureRows:
    """A figure with its rows, for Brain's sources sheet.

    Attributes:
        figure_id: As asked.
        title: The figure's ``label``.
        formula: The figure's ``formula``.
        cents: The figure's ``cents``.
        rows: One `SourceLine` per source, in the figure's ``sources`` order.
        categories: Every distinct non-NULL category of the principal's transactions, sorted,
            for the category picker.
    """

    figure_id: str
    title: str
    formula: str
    cents: int
    rows: tuple[SourceLine, ...]
    categories: tuple[str, ...]


def budget_figure_id(category: str) -> str:
    """The figure id of a budget line: ``"budget-" + category.encode().hex()``."""
    return "budget-" + category.encode().hex()


def months_ending(month: str, count: int) -> tuple[str, ...]:
    """The ``count`` months ending with ``month`` (``YYYY-MM``), oldest first.

    Args:
        month: The last month.
        count: How many, at least 1.

    Returns:
        ``YYYY-MM`` strings; ``months_ending("2026-02", 3)`` is 2025-12, 2026-01, 2026-02.
    """
    year_str, m_str = month.split("-")
    year, m = int(year_str), int(m_str)
    result: list[str] = []
    for i in range(count):
        m2 = m - i
        y2 = year
        while m2 <= 0:
            m2 += 12
            y2 -= 1
        result.append(f"{y2:04d}-{m2:02d}")
    result.reverse()
    return tuple(result)


def cash_flow(conn: sqlite3.Connection, principal: str, month: str) -> CashFlow:
    """Money in and out of the principal's accounts in ``month``, as `CashFlow` documents.

    Rows: ``transactions`` joined to ``accounts`` where ``accounts.principal = principal``,
    ``date`` starts with ``month + "-"``, ``inter_principal_link IS NULL`` and the category is
    NULL or not ``TRANSFER`` case-insensitively. Select with SQL; add in Python.

    Args:
        conn: The restricted store (row factory ``sqlite3.Row``).
        principal: Whose money.
        month: ``YYYY-MM``.

    Returns:
        The month's flow; zero figures with no sources when nothing moved.
    """
    rows = conn.execute(
        """
        SELECT t.id, t.amount_cents
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        WHERE a.principal = ?
          AND t.date LIKE ? || "-%"
          AND t.inter_principal_link IS NULL
          AND (t.category IS NULL OR UPPER(t.category) != 'TRANSFER')
        """,
        (principal, month),
    ).fetchall()

    in_cents = 0
    out_cents = 0
    in_ids: list[str] = []
    out_ids: list[str] = []

    for row in rows:
        cid = row["id"]
        amt = row["amount_cents"]
        if amt > 0:
            in_cents += amt
            in_ids.append(cid)
        elif amt < 0:
            out_cents -= amt
            out_ids.append(cid)

    n_in = len(in_ids)
    n_out = len(out_ids)

    money_in = Figure(
        label=f"Money in {month}",
        principal=principal,
        cents=in_cents,
        formula=f"sum of {n_in} payments in",
        sources=tuple(sorted(f"transactions:{cid}" for cid in in_ids)),
    )

    money_out = Figure(
        label=f"Money out {month}",
        principal=principal,
        cents=out_cents,
        formula=f"sum of {n_out} payments out",
        sources=tuple(sorted(f"transactions:{cid}" for cid in out_ids)),
    )

    return CashFlow(month=month, money_in=money_in, money_out=money_out)


def import_states(
    conn: sqlite3.Connection, principal: str, today: dt.date
) -> tuple[ImportState, ...]:
    """One `ImportState` per finance account of the principal, sorted by account id.

    Args:
        conn: The restricted store.
        principal: Whose accounts.
        today: For the ``"due"`` rule.

    Returns:
        The states; empty when the principal has no finance accounts.
    """
    rows = conn.execute(
        """
        SELECT a.id, a.institution, a.last4
        FROM accounts a
        WHERE a.domain = 'finance'
          AND a.principal = ?
        ORDER BY a.id
        """,
        (principal,),
    ).fetchall()

    result: list[ImportState] = []
    for acc in rows:
        batch = conn.execute(
            """
            SELECT imported, source_file
            FROM import_batches
            WHERE account_id = ?
            ORDER BY imported DESC
            LIMIT 1
            """,
            (acc["id"],),
        ).fetchone()

        last_imported = batch["imported"] if batch else None
        last_file = batch["source_file"] if batch else None

        if last_imported is None:
            status: Literal["current", "due", "waiting"] = "waiting"
        else:
            import_date = dt.date.fromisoformat(last_imported[:10])
            delta = (today - import_date).days
            status = "due" if delta > DUE_AFTER_DAYS else "current"

        result.append(
            ImportState(
                account_id=acc["id"],
                institution=acc["institution"],
                last4=acc["last4"],
                last_imported=last_imported,
                last_file=last_file,
                status=status,
            )
        )

    return tuple(result)


def view(
    conn: sqlite3.Connection,
    principal: str,
    today: dt.date,
    *,
    budget: Mapping[str, int] | None = None,
) -> FinanceView:
    """Build the page as `FinanceView` documents each field.

    ``budget`` defaults to ``monthly.budgets_for(conn, principal, month)``. Uses
    ``figures.budget_vs_actual``, ``figures.net_worth``, `cash_flow`, `months_ending` and
    `import_states`; adds no money of its own except picking ``.cents`` for the sparkline.

    Args:
        conn: The restricted store.
        principal: Whose finances.
        today: The day the page is for.
        budget: Override the stored budgets (tests).

    Returns:
        The page.
    """
    month = today.strftime("%Y-%m")
    day = today.day
    # days_in_month: last day of this month
    if today.month == 12:
        days_in_month = 31
    else:
        days_in_month = (
            dt.date(today.year, today.month + 1, 1) - dt.date(today.year, today.month, 1)
        ).days

    if budget is None:
        from aiplatform.personal.monthly import budgets_for

        budget = budgets_for(conn, principal, month)

    budget_lines = budget_vs_actual(conn, principal, month, budget)

    nw = net_worth(conn, principal, today.isoformat())

    # net_worth_spark: for each of the CASH_FLOW_MONTHS months ending this month,
    # compute net worth as of the month's end (or today for the current month)
    months = months_ending(month, CASH_FLOW_MONTHS)
    spark: list[int] = []
    for m in months:
        if m == month:
            as_of = today.isoformat()
        else:
            from aiplatform.personal.monthly import month_end

            as_of = month_end(m)
        spark.append(net_worth(conn, principal, as_of).cents)

    cash_flows = tuple(cash_flow(conn, principal, m) for m in months)

    imports = import_states(conn, principal, today)

    return FinanceView(
        principal=principal,
        month=month,
        day=day,
        days_in_month=days_in_month,
        budget=tuple(budget_lines),
        net_worth=nw,
        net_worth_spark=tuple(spark),
        cash_flow=cash_flows,
        imports=imports,
    )


def figure_rows(
    conn: sqlite3.Connection,
    principal: str,
    figure_id: str,
    today: dt.date,
    *,
    budget: Mapping[str, int] | None = None,
) -> FigureRows | None:
    """The figure named ``figure_id`` (module docstring) on the page for ``today``, with rows.

    Recompute the figure with `view` (passing ``budget`` on), then read
    each source row by id. A ``cash-<YYYY-MM>`` figure's rows are money in then money out,
    each part in its sources order, and its ``cents`` is in minus out; ``title``
    ``f"Cash flow {month}"``, ``formula`` ``"money in minus money out"``. Only months in the
    page's span are known.

    Args:
        conn: The restricted store.
        principal: Whose figure; another principal's rows can never appear.
        figure_id: The id Brain sent.
        today: The page's day.
        budget: Passed to `view` (tests).

    Returns:
        The figure and rows, or None for an unknown or malformed id.
    """
    fv = view(conn, principal, today, budget=budget)
    result = _resolve_figure(fv, figure_id)
    if result is None:
        return None
    _fig, title, formula, cents, sources = result

    rows: list[SourceLine] = []
    for s in sources:
        sl = _source_line(conn, principal, s)
        if sl is not None:
            rows.append(sl)

    categories = _categories(conn, principal)

    return FigureRows(
        figure_id=figure_id,
        title=title,
        formula=formula,
        cents=cents,
        rows=tuple(rows),
        categories=categories,
    )


def _resolve_figure(
    fv: FinanceView, figure_id: str
) -> tuple[Figure, str, str, int, tuple[str, ...]] | None:
    """Parse figure_id and return (figure, title, formula, cents, sources) or None."""
    if figure_id == "net-worth":
        fig = fv.net_worth
        return (fig, fig.label, fig.formula, fig.cents, fig.sources)

    if figure_id.startswith("budget-"):
        return _resolve_budget(fv, figure_id)

    if figure_id.startswith("cash-"):
        return _resolve_cash(fv, figure_id)

    return None


def _resolve_budget(
    fv: FinanceView, figure_id: str
) -> tuple[Figure, str, str, int, tuple[str, ...]] | None:
    """Resolve a budget-<hex> figure id."""
    hex_part = figure_id[len("budget-") :]
    try:
        category = bytes.fromhex(hex_part).decode()
    except ValueError:
        return None
    for bl in fv.budget:
        if bl.category == category:
            fig = bl.actual
            return (fig, fig.label, fig.formula, fig.cents, fig.sources)
    return None


def _resolve_cash(
    fv: FinanceView, figure_id: str
) -> tuple[Figure, str, str, int, tuple[str, ...]] | None:
    """Resolve a cash-<YYYY-MM> figure id."""
    month = figure_id[len("cash-") :]
    for cf in fv.cash_flow:
        if cf.month == month:
            in_fig = cf.money_in
            out_fig = cf.money_out
            return (
                Figure(
                    label=f"Cash flow {month}",
                    principal=fv.principal,
                    cents=in_fig.cents - out_fig.cents,
                    formula="money in minus money out",
                    sources=in_fig.sources + out_fig.sources,
                ),
                f"Cash flow {month}",
                "money in minus money out",
                in_fig.cents - out_fig.cents,
                in_fig.sources + out_fig.sources,
            )
    return None


def _source_line(conn: sqlite3.Connection, principal: str, source: str) -> SourceLine | None:
    """Build a SourceLine from a ``table:id`` source string."""
    table, row_id = source.split(":", 1)

    if table == "transactions":
        row = conn.execute(
            """
            SELECT t.date, t.amount_cents, t.payee, t.category,
                   a.institution, a.last4
            FROM transactions t
            JOIN accounts a ON a.id = t.account_id
            WHERE a.principal = ? AND t.id = ?
            """,
            (principal, row_id),
        ).fetchone()
        if row is None:
            return None
        last4 = row["last4"]
        institution = row["institution"]
        account_str = f"{institution} {last4}" if last4 else institution
        return SourceLine(
            id=source,
            day=row["date"],
            text=row["payee"],
            account=account_str,
            cents=row["amount_cents"],
            category=row["category"],
        )

    if table == "balances":
        row = conn.execute(
            """
            SELECT b.as_of, b.balance_cents,
                   a.institution, a.last4
            FROM balances b
            JOIN accounts a ON a.id = b.account_id
            WHERE a.principal = ? AND b.id = ?
            """,
            (principal, row_id),
        ).fetchone()
        if row is None:
            return None
        last4 = row["last4"]
        institution = row["institution"]
        account_str = f"{institution} {last4}" if last4 else institution
        return SourceLine(
            id=source,
            day=row["as_of"],
            text="Balance",
            account=account_str,
            cents=row["balance_cents"],
            category=None,
        )

    return None


def _categories(conn: sqlite3.Connection, principal: str) -> tuple[str, ...]:
    """Distinct non-NULL categories for the principal, sorted."""
    rows = conn.execute(
        """
        SELECT DISTINCT t.category
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        WHERE a.principal = ? AND t.category IS NOT NULL
        ORDER BY t.category
        """,
        (principal,),
    ).fetchall()
    return tuple(row["category"] for row in rows)
