"""One past month as the figures behind Finance's monthly recap (spec 20.9).

Brain plays a month back as a story of full-screen cards. Every figure on a card is worked out
here, in integer cents, from the restricted store's own rows; no model writes a number or a word.
Read-only, and one principal per call (20.4): money between principals and transactions filed
under ``transfer`` are neither spending nor income, as in ``finance_view``.

A figure that the month's statements can't back is left out instead of guessed. While an account
that is normally used has no statement for the month (`Recap.waiting`), nothing is compared with
the month before, and the most visited place, the days without spending and the title stay empty.
"""

import datetime as dt
import re
import sqlite3
import string
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from aiplatform.personal import finance_view, monthly
from aiplatform.personal.figures import UNCATEGORIZED, net_worth

HOUSING = frozenset({"home", "housing", "mortgage", "rent"})
"""Category names (case-folded) kept out of the top list: the same payment leads every month."""

NET_WORTH_MONTHS = 6
"""How many month-ends the net worth card covers."""

PLACE_VISITS = 3
"""A place needs this many days with a payment to be called the most visited."""

BIG_SHARE = 0.2
REGULAR_VISITS = 9
QUIET_DAYS = 10
STEADY_SHARE = 0.05
"""The limits that decide a month's title (`Recap.title`)."""

Title = Literal["big", "regular", "quiet", "steady", "full"]

_PROCESSOR = re.compile(r"(?:dd|ic|paypal|pp|py|sp|sq|tst)\s*\*\s*", re.IGNORECASE)
_STORE_NUMBER = re.compile(r"#\w+|\d{3,}")


@dataclass(frozen=True)
class Payment:
    """One payment out.

    Attributes:
        id: The transaction's id.
        day: Day of the month.
        payee: The payee as the statement has it.
        place: `place_name` of the payee.
        category: The category, or ``figures.UNCATEGORIZED``.
        cents: The amount, above 0.
    """

    id: str
    day: int
    payee: str
    place: str
    category: str
    cents: int


@dataclass(frozen=True)
class CategoryTotal:
    """One category's spending.

    Attributes:
        category: Its name.
        cents: Spent in the month; 0 when only the month before has some.
        previous_cents: Spent in the month before, or None when the months can't be compared.
        previous_rank: Its place, from 1, in the month before's list without housing; None when
            it wasn't there or the months can't be compared.
        housing: Whether the name is one of `HOUSING`.
    """

    category: str
    cents: int
    previous_cents: int | None
    previous_rank: int | None
    housing: bool


@dataclass(frozen=True)
class Place:
    """The place with a payment on the most days.

    Attributes:
        name: `place_name` of its payees.
        visits: Days with a payment there.
        cents: Spent there in the month.
        weekday: The weekday (0 is Monday) most of the visits fell on, or None when several share it.
    """

    name: str
    visits: int
    cents: int
    weekday: int | None


@dataclass(frozen=True)
class QuietDays:
    """Days without a payment out.

    Attributes:
        days: The days of the month, in order.
        longest: The length of the longest run of them.
        longest_ends: The last day of that run (the first such run), or None without any.
    """

    days: tuple[int, ...]
    longest: int
    longest_ends: int | None


@dataclass(frozen=True)
class BudgetTotal:
    """One budgeted category: what was planned and what was spent."""

    category: str
    budget_cents: int
    cents: int


@dataclass(frozen=True)
class MonthEnd:
    """Net worth on the last day of one month (``YYYY-MM``)."""

    month: str
    cents: int


@dataclass(frozen=True)
class Recap:
    """One principal's month.

    Attributes:
        month: ``YYYY-MM``.
        days_in_month: How many days it has.
        compared: Whether the month before has payments out and neither month waits for a
            statement.
        waiting: The accounts without a statement that moved money in one of the two months
            before, as ``<institution> ••<last4>``.
        money_in_cents: ``finance_view.cash_flow`` for the month.
        money_out_cents: The same; also the sum of ``payments``.
        payments: Every payment out, by day and id.
        categories: Biggest first, then by name; a category that only the month before has
            comes last, with 0.
        place: The most visited place, or None.
        quiet: Days without a payment, or None while a statement is missing.
        budgets: Every category with a budget above 0, biggest budget first, then by name.
        net_worth: Month-ends up to this one, oldest first; months before the first balance are
            left out.
        net_worth_change_cents: This month-end against the one before, or None when an account's
            first balance came in between (that isn't money earned) or a statement is missing.
        title: The first that fits: ``big``, one payment outside housing of at least `BIG_SHARE`
            of all payments; ``regular``, a place with `REGULAR_VISITS` visits; ``quiet``,
            `QUIET_DAYS` days without a payment; ``steady``, payments within `STEADY_SHARE` of
            the month before; otherwise ``full``. None without payments or while a statement is
            missing.
    """

    month: str
    days_in_month: int
    compared: bool
    waiting: tuple[str, ...]
    money_in_cents: int
    money_out_cents: int
    payments: tuple[Payment, ...]
    categories: tuple[CategoryTotal, ...]
    place: Place | None
    quiet: QuietDays | None
    budgets: tuple[BudgetTotal, ...]
    net_worth: tuple[MonthEnd, ...]
    net_worth_change_cents: int | None
    title: Title | None


def place_name(payee: str) -> str:
    """The name to show and to count visits by, from a statement's payee.

    A card processor's prefix (``SQ *``) and a reference after ``*`` go, and so do store numbers
    after the first word. Shouted names get capitals only at the start of words.

    Args:
        payee: The payee as the statement has it.

    Returns:
        The name; the payee itself, trimmed, when nothing else would be left.
    """
    text = " ".join(payee.split())
    bare = _PROCESSOR.sub("", text, count=1) if _PROCESSOR.match(text) else text.split("*")[0]
    first, *rest = bare.split() or [text]
    name = " ".join([first, *(word for word in rest if not _STORE_NUMBER.fullmatch(word))])
    return string.capwords(name) if name.isupper() else name


def _payments(conn: sqlite3.Connection, principal: str, month: str) -> tuple[Payment, ...]:
    """The month's payments out, by day and id (the rows ``cash_flow`` counts as money out)."""
    rows = conn.execute(
        "SELECT t.id, t.date, t.payee, t.category, t.amount_cents FROM transactions t "
        "JOIN accounts a ON a.id = t.account_id WHERE a.principal = ? AND t.date LIKE ? || '-%' "
        "AND t.amount_cents < 0 AND t.inter_principal_link IS NULL "
        "AND (t.category IS NULL OR UPPER(t.category) != 'TRANSFER') ORDER BY t.date, t.id",
        (principal, month),
    ).fetchall()
    return tuple(
        Payment(
            id=str(row["id"]),
            day=int(row["date"][8:]),
            payee=row["payee"],
            place=place_name(row["payee"]),
            category=row["category"] or UNCATEGORIZED,
            cents=-row["amount_cents"],
        )
        for row in rows
    )


def _waiting(conn: sqlite3.Connection, close: monthly.MonthlyClose) -> tuple[str, ...]:
    """The close's missing statements of accounts that moved money in the two months before."""
    before = finance_view.months_ending(close.month, 3)[0]
    names = []
    for missing in close.missing_statements:
        used = conn.execute(
            "SELECT 1 FROM transactions WHERE account_id = ? AND date >= ? AND date < ? LIMIT 1",
            (missing.account_id, f"{before}-01", f"{close.month}-01"),
        ).fetchone()
        if used is not None:
            digits = f" ••{missing.last4}" if missing.last4 else ""
            names.append(" ".join(missing.institution.split()) + digits)
    return tuple(names)


def _spent(payments: tuple[Payment, ...]) -> list[tuple[str, int]]:
    """Category and cents, biggest first, then by name."""
    totals: Counter[str] = Counter()
    for payment in payments:
        totals[payment.category] += payment.cents
    return sorted(totals.items(), key=lambda item: (-item[1], item[0]))


def _categories(
    now: tuple[Payment, ...], before: tuple[Payment, ...] | None
) -> tuple[CategoryTotal, ...]:
    """The month's categories against the month before, when they can be compared."""
    spent = _spent(now)
    earlier = _spent(before or ())
    ranked = [name for name, _ in earlier if name.casefold() not in HOUSING]
    was = dict(earlier)
    named = {name for name, _ in spent}
    gone = [(name, 0) for name, _ in earlier if name not in named]
    return tuple(
        CategoryTotal(
            category=name,
            cents=cents,
            previous_cents=None if before is None else was.get(name, 0),
            previous_rank=ranked.index(name) + 1 if name in ranked else None,
            housing=name.casefold() in HOUSING,
        )
        for name, cents in [*spent, *gone]
    )


def _place(payments: tuple[Payment, ...], month: str) -> Place | None:
    """The place with payments on the most days; ties go to the most spent, then the name."""
    found: dict[str, list[Payment]] = {}
    for payment in payments:
        found.setdefault(payment.place.casefold(), []).append(payment)

    def order(key: str) -> tuple[int, int, str]:
        rows = found[key]
        return (-len({row.day for row in rows}), -sum(row.cents for row in rows), key)

    if not found:
        return None
    rows = found[min(found, key=order)]
    days = {row.day for row in rows}
    if len(days) < PLACE_VISITS:
        return None
    first = dt.date.fromisoformat(f"{month}-01").weekday()
    weekdays = Counter((first + day - 1) % 7 for day in days).most_common(2)
    alone = len(weekdays) == 1 or weekdays[0][1] > weekdays[1][1]
    favourite = weekdays[0][0] if alone else None
    return Place(rows[0].place, len(days), sum(row.cents for row in rows), favourite)


def _quiet(payments: tuple[Payment, ...], days_in_month: int) -> QuietDays:
    """The days without a payment, and the first of the longest runs of them."""
    busy = {payment.day for payment in payments}
    quiet = tuple(day for day in range(1, days_in_month + 1) if day not in busy)
    longest, ends, run = 0, None, 0
    for day in range(1, days_in_month + 1):
        run = 0 if day in busy else run + 1
        if run > longest:
            longest, ends = run, day
    return QuietDays(quiet, longest, ends)


def _net_worth(
    conn: sqlite3.Connection, principal: str, month: str
) -> tuple[tuple[MonthEnd, ...], int | None]:
    """The month-ends with a balance, and the change since the one before."""
    months = finance_view.months_ending(month, NET_WORTH_MONTHS)
    figures = [(each, net_worth(conn, principal, monthly.month_end(each))) for each in months]
    points = tuple(MonthEnd(each, figure.cents) for each, figure in figures if figure.sources)
    before, now = figures[-2][1], figures[-1][1]
    # One source per account that has a balance by then, and an account never loses its balances.
    same = bool(now.sources) and len(before.sources) == len(now.sources)
    return points, now.cents - before.cents if same else None


def _title(
    payments: tuple[Payment, ...],
    place: Place | None,
    quiet: QuietDays,
    before: tuple[Payment, ...] | None,
) -> Title | None:
    """The first title that fits, as `Recap.title` lists them."""
    if not payments:
        return None
    total = sum(payment.cents for payment in payments)
    biggest = max((p.cents for p in payments if p.category.casefold() not in HOUSING), default=0)
    earlier = sum(payment.cents for payment in before or ())
    if biggest >= total * BIG_SHARE:
        return "big"
    if place is not None and place.visits >= REGULAR_VISITS:
        return "regular"
    if len(quiet.days) >= QUIET_DAYS:
        return "quiet"
    if earlier and abs(total - earlier) <= earlier * STEADY_SHARE:
        return "steady"
    return "full"


def collect(conn: sqlite3.Connection, principal: str, month: str) -> Recap:
    """The recap as `Recap` documents each field.

    Args:
        conn: The restricted store (row factory ``sqlite3.Row``).
        principal: Whose month.
        month: ``YYYY-MM``, a month that is over.

    Returns:
        The recap; without payments the lists are empty and the money is 0.
    """
    close = monthly.collect(conn, principal, month)
    previous = finance_view.months_ending(month, 2)[0]
    waiting = _waiting(conn, close)
    payments = _payments(conn, principal, month)
    earlier = _payments(conn, principal, previous)
    late = waiting or _waiting(conn, monthly.collect(conn, principal, previous))
    before = earlier if earlier and not late else None
    flow = finance_view.cash_flow(conn, principal, month)
    days = int(monthly.month_end(month)[8:])
    place = None if waiting else _place(payments, month)
    quiet = _quiet(payments, days)
    points, change = _net_worth(conn, principal, month)
    planned = [
        BudgetTotal(line.category, line.budget_cents, line.actual.cents)
        for line in close.budget
        if line.budget_cents > 0 and line.category.casefold() != finance_view.TRANSFER
    ]
    return Recap(
        month=month,
        days_in_month=days,
        compared=before is not None,
        waiting=waiting,
        money_in_cents=flow.money_in.cents,
        money_out_cents=flow.money_out.cents,
        payments=payments,
        categories=_categories(payments, before),
        place=place,
        quiet=None if waiting else quiet,
        budgets=tuple(sorted(planned, key=lambda line: -line.budget_cents)),
        net_worth=points,
        net_worth_change_cents=None if waiting else change,
        title=None if waiting else _title(payments, place, quiet, before),
    )
