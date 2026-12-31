"""Figures from code: every money figure an agent shows is computed here (spec 20.9, 25.2).

Phase 10, decision 232. The model explains figures but never calculates them. Each `Figure`
carries its formula and the ids of the rows it was computed from, so an answer can show its
sources, and the "figures from code" suite compares each with an independent computation for
an exact match. Figures are always for one principal (20.4: no mixing); a combined view is
built by the caller from per-principal figures and shows each share.

Spending rules (20.4, 20.9): spending is money out (``amount_cents < 0``) of the principal's
accounts, shown as a positive number. A transaction labeled inter-principal
(``inter_principal_link`` set) is never spending or income for either side, nor is a move
between the principal's own accounts (`counted_rows`).
"""

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass

from aiplatform.personal.months import month_end
from aiplatform.personal.transfers import own_moves

UNCATEGORIZED = "uncategorized"


class FigureError(ValueError):
    """A figure was built without its provenance."""


@dataclass(frozen=True)
class Figure:
    """One computed amount with where it came from.

    Attributes:
        label: What it is, for example ``"Groceries spending 2026-11"``.
        principal: Whose figure it is.
        cents: The value in integer cents.
        formula: How it was computed, in words a person can check.
        sources: ``"<table>:<id>"`` for every row used, sorted; empty only when ``cents`` is 0.
    """

    label: str
    principal: str
    cents: int
    formula: str
    sources: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a figure without a label, principal or formula, or a non-zero one without rows.

        Raises:
            FigureError: The figure lacks provenance.
        """
        if not self.label or not self.principal or not self.formula:
            raise FigureError("a figure needs a label, a principal and a formula")
        if self.cents != 0 and not self.sources:
            raise FigureError(f"{self.label}: a non-zero figure needs its source rows")
        if list(self.sources) != sorted(self.sources):
            raise FigureError(f"{self.label}: sources must be sorted")


@dataclass(frozen=True)
class BudgetLine:
    """One category of a month's budget against actual spending."""

    category: str
    budget_cents: int
    actual: Figure
    remaining_cents: int


def counted_rows(conn: sqlite3.Connection, principal: str, month: str) -> list[sqlite3.Row]:
    """The month's transactions that are spending or income, not moves of the same money.

    Left out are linked rows, rows with the category transfer, both sides of what
    ``transfers.own_moves`` finds (paying off an imported card, whose purchases already are the
    spending), and money arriving on a card or loan (a payment to it, or a refund).

    Args:
        conn: The restricted store (row factory ``sqlite3.Row``).
        principal: Whose accounts.
        month: ``YYYY-MM``.

    Returns:
        ``id``, ``category`` and ``amount_cents`` of each, by date and id.
    """
    rows = conn.execute(
        "SELECT t.id, t.category, t.amount_cents FROM transactions t "
        "JOIN accounts a ON a.id = t.account_id WHERE a.principal = ? AND t.date LIKE ? || '-%' "
        "AND t.inter_principal_link IS NULL "
        "AND (t.category IS NULL OR UPPER(t.category) != 'TRANSFER') "
        "AND (t.amount_cents < 0 OR a.type NOT IN ('credit', 'loan')) ORDER BY t.date, t.id",
        (principal, month),
    ).fetchall()
    moved = own_moves(conn, principal, f"{month}-01", month_end(month))
    return [row for row in rows if row["id"] not in moved]


def spending_by_category(conn: sqlite3.Connection, principal: str, month: str) -> dict[str, Figure]:
    """The principal's spending in ``month`` (``YYYY-MM``) per category.

    Rows: `counted_rows` with ``amount_cents < 0``. A
    NULL category counts as ``UNCATEGORIZED``. Each category's figure: ``cents`` = the
    sum of ``-amount_cents``; ``label`` = ``f"{category} spending {month}"``; ``formula`` =
    ``f"sum of {n} payments out"``; ``sources`` = sorted ``"transactions:<id>"``. Categories with
    no rows are absent.

    Args:
        conn: The restricted store.
        principal: Whose spending.
        month: ``YYYY-MM``.

    Returns:
        Category name to figure.
    """
    rows = [row for row in counted_rows(conn, principal, month) if row["amount_cents"] < 0]

    categories: dict[str, list[tuple[str, int]]] = {}
    for row in rows:
        cat = row["category"] if row["category"] is not None else UNCATEGORIZED
        categories.setdefault(cat, []).append((row["id"], -row["amount_cents"]))

    result: dict[str, Figure] = {}
    for cat, entries in categories.items():
        total = sum(e[1] for e in entries)
        sources = tuple(sorted(f"transactions:{e[0]}" for e in entries))
        result[cat] = Figure(
            label=f"{cat} spending {month}",
            principal=principal,
            cents=total,
            formula=f"sum of {len(entries)} payments out",
            sources=sources,
        )
    return result


def budget_vs_actual(
    conn: sqlite3.Connection, principal: str, month: str, budget: Mapping[str, int]
) -> list[BudgetLine]:
    """Each category in ``budget`` or in `spending_by_category`, sorted by name.

    ``actual`` is the spending figure, or for a budgeted category with no spending a zero
    ``Figure`` (``formula`` ``"no payments out"``, no sources). ``budget_cents`` is 0 for a
    category with spending but no budget. ``remaining_cents = budget_cents - actual.cents``.

    Args:
        conn: The restricted store.
        principal: Whose budget.
        month: ``YYYY-MM``.
        budget: Category to budgeted cents for the month.

    Returns:
        One line per category.
    """
    spending = spending_by_category(conn, principal, month)

    all_categories = sorted(set(budget.keys()) | set(spending.keys()))

    result: list[BudgetLine] = []
    for cat in all_categories:
        if cat in spending:
            actual = spending[cat]
        else:
            actual = Figure(
                label=f"{cat} spending {month}",
                principal=principal,
                cents=0,
                formula="no payments out",
                sources=(),
            )
        budget_cents = budget.get(cat, 0)
        result.append(
            BudgetLine(
                category=cat,
                budget_cents=budget_cents,
                actual=actual,
                remaining_cents=budget_cents - actual.cents,
            )
        )
    return result


def net_worth(conn: sqlite3.Connection, principal: str, as_of: str) -> Figure:
    """The principal's net worth on ``as_of`` (``YYYY-MM-DD``) from account balances.

    For each account with ``principal``, take its ``balances`` row with the latest ``as_of`` on
    or before the date (ties cannot happen: one per day). Sum their ``balance_cents`` (a credit
    card's balance is stored negative by its import). ``label`` = ``f"Net worth {as_of}"``;
    ``formula`` = ``f"sum of latest balances of {n} accounts"``; ``sources`` = sorted
    ``"balances:<id>"``. Accounts with no balance by then are left out of ``n``.

    Args:
        conn: The restricted store.
        principal: Whose net worth.
        as_of: ``YYYY-MM-DD``.

    Returns:
        The figure; zero with no sources when no account has a balance yet.
    """
    rows = conn.execute(
        """
        SELECT b.id, b.balance_cents
        FROM balances b
        JOIN accounts a ON a.id = b.account_id
        WHERE a.principal = ?
          AND b.as_of <= ?
          AND b.as_of = (
              SELECT MAX(b2.as_of)
              FROM balances b2
              WHERE b2.account_id = b.account_id
                AND b2.as_of <= ?
          )
        """,
        (principal, as_of, as_of),
    ).fetchall()

    total = sum(row["balance_cents"] for row in rows)
    sources = tuple(sorted(f"balances:{row['id']}" for row in rows))
    n = len(rows)
    return Figure(
        label=f"Net worth {as_of}",
        principal=principal,
        cents=total,
        formula=f"sum of latest balances of {n} accounts",
        sources=sources,
    )
