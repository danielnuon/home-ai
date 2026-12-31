"""The Owner's made-up monthly recaps, worked out from made-up payments by the real code.

The payments go into an empty store in memory and ``aiplatform.personal.recap`` reads them back,
so the preview's cards always agree with each other and with what the Mac would answer.
"""

import hashlib
import itertools
import sqlite3
from contextlib import closing
from dataclasses import asdict
from functools import cache

from aiplatform.personal import monthly, recap
from aiplatform.personal.schema import RESTRICTED_MIGRATIONS
from aiplatform.personal.store import migrate
from control_center.contract.recap import FinanceRecap

MONTHS = ("2026-09", "2026-08")
"""The filed months, newest first; the same as the mock's closes."""

BUDGETS = {"Home": 1500, "Groceries": 560, "Dining": 260, "Shopping": 300, "Transport": 180}

PAYMENTS: dict[str, list[tuple[str, str, list[tuple[int, float]]]]] = {
    "2026-07": [
        ("Hearth Rentals", "Home", [(1, 1450)]),
        ("FERNHILL MARKET 0012", "Groceries", [(5, 71.2), (12, 88.15), (19, 64.9), (26, 90.4)]),
        ("SQ *BLUE DOOR COFFEE", "Dining", [(3, 6.5), (11, 7.25), (24, 6.5)]),
        ("Nine Lanterns", "Dining", [(17, 58.4)]),
        ("Brightside Power", "Utilities", [(12, 121)]),
        ("Metro card", "Transport", [(2, 40)]),
    ],
    "2026-08": [
        ("Hearth Rentals", "Home", [(1, 1450)]),
        ("FERNHILL MARKET 0012", "Groceries", [(2, 82.1), (9, 74.35), (16, 95.6), (30, 61.8)]),
        ("SQ *BLUE DOOR COFFEE", "Dining", [(4, 6.5), (11, 7.25), (18, 6.5), (28, 7.25)]),
        ("Nine Lanterns", "Dining", [(8, 44.6), (22, 61.3)]),
        ("Harbor Cycles", "Shopping", [(15, 612)]),
        ("Brightside Power", "Utilities", [(12, 118)]),
        ("Metro card", "Transport", [(3, 40), (17, 40)]),
    ],
    "2026-09": [
        ("Hearth Rentals", "Home", [(1, 1450)]),
        (
            "FERNHILL MARKET 0012",
            "Groceries",
            [(5, 96.4), (12, 71.85), (19, 88.2), (26, 79.6), (29, 41.15)],
        ),
        (
            "SQ *BLUE DOOR COFFEE",
            "Dining",
            [(day, 6.5) for day in (2, 5, 8, 12, 15, 18, 19, 22, 25, 26, 29)],
        ),
        ("Nine Lanterns", "Dining", [(11, 52.7), (25, 47.9)]),
        ("Pine & Paper", "Shopping", [(14, 118.45), (24, 76.1)]),
        ("Brightside Power", "Utilities", [(10, 109)]),
        ("Metro card", "Transport", [(3, 40), (17, 40)]),
        ("Little Owl Cinema", "Fun", [(18, 24.5)]),
    ],
}
"""Month to payee, category and the days and dollars paid."""

BALANCES = {
    "2026-05": 40_120,
    "2026-06": 42_905,
    "2026-07": 46_880,
    "2026-08": 50_610,
    "2026-09": 54_398,
    "2026-10": 55_120,
}
"""Net worth in dollars near the end of each month; October's shows that September is whole."""


def _store() -> sqlite3.Connection:
    """An empty store with the payments above in one account."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    conn.row_factory = sqlite3.Row
    migrate(conn, RESTRICTED_MIGRATIONS)
    conn.execute("INSERT INTO principals VALUES ('me', 'Owner', 'self', NULL)")
    conn.execute(
        "INSERT INTO accounts (id, domain, principal, institution, type, last4) "
        "VALUES ('acct', 'finance', 'me', 'Example Bank', 'checking', '0001')"
    )
    number = itertools.count(1)

    def pay(date: str, cents: int, payee: str, category: str) -> None:
        row = next(number)
        conn.execute(
            "INSERT INTO transactions (id, account_id, date, amount_cents, payee, category, "
            "source_file, source_row, fingerprint) VALUES (?, 'acct', ?, ?, ?, ?, 'x.csv', ?, ?)",
            (
                f"R-{row:03d}",
                date,
                cents,
                payee,
                category,
                row,
                hashlib.sha256(str(row).encode()).hexdigest(),
            ),
        )

    for month, places in PAYMENTS.items():
        pay(f"{month}-01", 640_000, "Pay", "Income")
        for payee, category, paid in places:
            for day, dollars in paid:
                pay(f"{month}-{day:02d}", -round(dollars * 100), payee, category)
    for month, dollars in BALANCES.items():
        conn.execute(
            "INSERT INTO balances (id, account_id, as_of, balance_cents, source_file) "
            "VALUES (?, 'acct', ?, ?, 'x.ofx')",
            (month, f"{month}-28", dollars * 100),
        )
    for category, budget in BUDGETS.items():
        conn.execute(
            "INSERT INTO budgets (id, principal, category, cents, start_month) "
            "VALUES (?, 'me', ?, ?, '2026-01')",
            (category, category, budget * 100),
        )
    return conn


@cache
def recaps() -> dict[str, FinanceRecap]:
    """The Owner's recaps by month, newest first; the parents have none."""
    with closing(_store()) as conn:
        return {
            month: FinanceRecap.model_validate(asdict(recap.collect(conn, "me", month)))
            for month in MONTHS
        }


def closes() -> dict[str, str]:
    """The filed report of the same months, newest first, as the monthly job writes it."""
    with closing(_store()) as conn:
        return {
            month: monthly.render(monthly.collect(conn, "me", month), "Owner") for month in MONTHS
        }
