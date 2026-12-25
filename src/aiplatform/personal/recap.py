"""One past month as the figures behind Finance's monthly recap (spec 20.9).

Brain plays a month back as a story of full-screen cards. Every figure on a card is worked out
here, in integer cents, from the restricted store's own rows; no model writes a number or a word.
Read-only, and one principal per call (20.4): money between principals and transactions filed
under ``transfer`` are neither spending nor income, as in ``finance_view``. Moves between the
principal's own accounts that nobody filed yet (``transfers.own_moves``), such as paying off a
card, aren't either; they are listed in `Recap.moves`, so nothing is left out unseen.

A figure that the month's statements can't back is left out instead of guessed. While an
account's statements may not cover the whole month (`Recap.waiting`), the totals, the comparison
with the month before, the budgets, the place, the quiet days and the title stay empty.
"""

import datetime as dt
import re
import sqlite3
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from aiplatform.personal import coverage, finance_view, monthly, transfers
from aiplatform.personal.figures import UNCATEGORIZED, budget_vs_actual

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
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
_VOWEL = re.compile(r"[AEIOUY]")
_NOT_A_PLACE = re.compile(
    r"\b(?:atm|autopay|cash app|check|cheque|payment|transfer|venmo|withdrawal|zelle)\b",
    re.IGNORECASE,
)
NO_NAME = "Unnamed"
"""Shown for a payee without a readable character."""


@dataclass(frozen=True)
class Payment:
    """One payment out.

    Attributes:
        id: The transaction's id.
        day: Day of the month.
        payee: The payee on one line, without control characters.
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
        weekday: The weekday (0 is Monday) most visits fell on, or None when several share it.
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
        compared: Whether both months have payments out and are covered in full by the same
            accounts.
        waiting: The accounts whose statements may leave out part of the month
            (``coverage.open_accounts``), as ``<institution> ••<last4>``.
        money_in_cents: What came in, moves left out and nothing that arrives on a credit card
            or loan counted; None while an account waits.
        money_out_cents: The sum of ``payments``; None while an account waits.
        payments: Every payment out, by day and id.
        moves: The payments left out as moves between own accounts, by day and id.
        categories: Biggest first, then by name; a category that only the month before has
            comes last, with 0. Compared only when every payment of both months has a category.
        place: The most visited place, or None. Checks, cash and payments to people aren't.
        quiet: Days without a payment, or None without payments or while an account waits.
        budgets: Every category with a budget above 0, biggest budget first, then by name;
            empty while an account waits or a payment has no category.
        net_worth: The month-ends that every account has a balance for, back from this month to
            the first that lacks one or has other accounts, oldest first. An account that
            reached 0 needs no newer balance.
        net_worth_change_cents: The last of those against the one before, or None without it.
        title: The first that fits: ``big``, one payment of at least `BIG_SHARE` of all, with a
            category other than housing and not refunded; ``regular``, a place with
            `REGULAR_VISITS` visits; ``quiet``, `QUIET_DAYS` days without a payment; ``steady``,
            payments within `STEADY_SHARE` of the month before; otherwise ``full``. None without
            payments or while an account waits.
        biggest: The id of the payment that the title ``big`` is about; None with other titles.
    """

    month: str
    days_in_month: int
    compared: bool
    waiting: tuple[str, ...]
    money_in_cents: int | None
    money_out_cents: int | None
    payments: tuple[Payment, ...]
    moves: tuple[Payment, ...]
    categories: tuple[CategoryTotal, ...]
    place: Place | None
    quiet: QuietDays | None
    budgets: tuple[BudgetTotal, ...]
    net_worth: tuple[MonthEnd, ...]
    net_worth_change_cents: int | None
    title: Title | None
    biggest: str | None


def _one_line(text: str) -> str:
    """``text`` without control and direction characters, on one line; `NO_NAME` if empty."""
    kept = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in text)
    return " ".join(kept.split()) or NO_NAME


def _quieter(word: str) -> str:
    """A shouted word with one capital; initials (``CVS``, ``AT&T``) and codes stay."""
    initials = len(word) <= 3 and not _VOWEL.search(unicodedata.normalize("NFD", word))
    return word.capitalize() if _WORD.fullmatch(word) and not initials else word


def place_name(payee: str) -> str:
    """The name to show and to count visits by, from a statement's payee.

    A card processor's prefix (``SQ *``) and a reference after ``*`` go, and so do store numbers
    after the first word. Shouted names get capitals only at the start of words.

    Args:
        payee: The payee as the statement has it.

    Returns:
        The name; the whole payee when nothing else would be left; `NO_NAME` for an empty one.
    """
    text = _one_line(payee)
    bare = _PROCESSOR.sub("", text, count=1) if _PROCESSOR.match(text) else text
    first, *rest = bare.split("*")[0].split() or [text]
    name = " ".join([first, *(word for word in rest if not _STORE_NUMBER.fullmatch(word))])
    return " ".join(map(_quieter, name.split())) if name.isupper() else name


@dataclass(frozen=True)
class _Flow:
    """One month's money: in, the payments out, the moves left out, and refunded payments."""

    came_cents: int
    payments: tuple[Payment, ...]
    moves: tuple[Payment, ...]
    refunded: frozenset[str]

    @property
    def sorted(self) -> bool:
        """Whether every payment has a category."""
        return all(payment.category != UNCATEGORIZED for payment in self.payments)


def _flow(conn: sqlite3.Connection, principal: str, month: str) -> _Flow:
    """The month's rows that ``finance_view.cash_flow`` counts, without moves."""
    rows = conn.execute(
        "SELECT t.id, t.date, t.payee, t.category, t.amount_cents, a.type FROM transactions t "
        "JOIN accounts a ON a.id = t.account_id WHERE a.principal = ? AND t.date LIKE ? || '-%' "
        "AND t.inter_principal_link IS NULL "
        "AND (t.category IS NULL OR UPPER(t.category) != 'TRANSFER') ORDER BY t.date, t.id",
        (principal, month),
    ).fetchall()
    moved = transfers.own_moves(conn, principal, f"{month}-01", monthly.month_end(month))
    came = 0
    out: list[Payment] = []
    for row in rows:
        if row["amount_cents"] < 0:
            out.append(
                Payment(
                    id=str(row["id"]),
                    day=int(row["date"][8:]),
                    payee=_one_line(row["payee"]),
                    place=place_name(row["payee"]),
                    category=row["category"] or UNCATEGORIZED,
                    cents=-row["amount_cents"],
                )
            )
        elif row["id"] not in moved and row["type"] not in {"credit", "loan"}:
            came += row["amount_cents"]
    payments = tuple(payment for payment in out if payment.id not in moved)
    return _Flow(
        came,
        payments,
        tuple(payment for payment in out if payment.id in moved),
        _refunded(conn, principal, month, payments),
    )


def _refunded(
    conn: sqlite3.Connection, principal: str, month: str, payments: tuple[Payment, ...]
) -> frozenset[str]:
    """The payments whose place gave back the same amount later."""
    rows = conn.execute(
        "SELECT t.payee, t.amount_cents, t.date FROM transactions t "
        "JOIN accounts a ON a.id = t.account_id WHERE a.principal = ? AND t.date >= ? "
        "AND t.amount_cents > 0",
        (principal, f"{month}-01"),
    ).fetchall()
    back = [(place_name(r["payee"]).casefold(), r["amount_cents"], r["date"]) for r in rows]
    return frozenset(
        payment.id
        for payment in payments
        if any(
            (place, cents) == (payment.place.casefold(), payment.cents)
            and date >= f"{month}-{payment.day:02d}"
            for place, cents, date in back
        )
    )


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
        if not _NOT_A_PLACE.search(payment.payee) and payment.place != NO_NAME:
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


def _net_worth(conn: sqlite3.Connection, principal: str, month: str) -> tuple[MonthEnd, ...]:
    """The month-ends as `Recap.net_worth` documents them, oldest first."""
    points: list[MonthEnd] = []
    accounts: set[str] | None = None
    for each in reversed(finance_view.months_ending(month, NET_WORTH_MONTHS)):
        rows = conn.execute(
            "SELECT b.account_id, max(b.as_of) AS as_of, b.balance_cents FROM balances b "
            "JOIN accounts a ON a.id = b.account_id WHERE a.principal = ? AND b.as_of <= ? "
            "GROUP BY b.account_id",
            (principal, monthly.month_end(each)),
        ).fetchall()
        named = {row["account_id"] for row in rows}
        stale = any(row["as_of"] < f"{each}-01" and row["balance_cents"] != 0 for row in rows)
        if not rows or stale or (accounts is not None and named != accounts):
            break
        accounts = named
        points.append(MonthEnd(each, sum(row["balance_cents"] for row in rows)))
    return tuple(reversed(points))


def _biggest(flow: _Flow) -> Payment | None:
    """The payment that ``big`` is about: not housing, not without a category, not refunded."""
    named = [p for p in flow.payments if p.category.casefold() not in {*HOUSING, UNCATEGORIZED}]
    return max((p for p in named if p.id not in flow.refunded), key=lambda p: p.cents, default=None)


def _title(
    flow: _Flow,
    place: Place | None,
    quiet: QuietDays,
    before: tuple[Payment, ...] | None,
) -> Title | None:
    """The first title that fits, as `Recap.title` lists them."""
    if not flow.payments:
        return None
    total = sum(payment.cents for payment in flow.payments)
    biggest = _biggest(flow)
    earlier = sum(payment.cents for payment in before or ())
    if biggest is not None and biggest.cents >= total * BIG_SHARE:
        return "big"
    if place is not None and place.visits >= REGULAR_VISITS:
        return "regular"
    if len(quiet.days) >= QUIET_DAYS:
        return "quiet"
    if earlier and abs(total - earlier) <= earlier * STEADY_SHARE:
        return "steady"
    return "full"


def _comparable(
    conn: sqlite3.Connection,
    principal: str,
    accounts: tuple[coverage.Span, ...],
    previous: str,
    month: str,
) -> _Flow | None:
    """The month before, or None without payments or when the same accounts don't cover it."""
    seen = tuple(span for span in accounts if span.first <= monthly.month_end(month))
    joined = any(span.first > monthly.month_end(previous) for span in seen)
    if joined or coverage.open_accounts(conn, seen, previous):
        return None
    flow = _flow(conn, principal, previous)
    return flow if flow.payments else None


def _budgets(conn: sqlite3.Connection, principal: str, month: str) -> tuple[BudgetTotal, ...]:
    """The month's budgets, biggest first; ``budget_vs_actual`` gives them by name."""
    plan = monthly.budgets_for(conn, principal, month)
    lines = [
        BudgetTotal(line.category, line.budget_cents, line.actual.cents)
        for line in budget_vs_actual(conn, principal, month, plan)
        if line.budget_cents > 0 and line.category.casefold() != finance_view.TRANSFER
    ]
    return tuple(sorted(lines, key=lambda line: -line.budget_cents))


def collect(conn: sqlite3.Connection, principal: str, month: str) -> Recap:
    """The recap as `Recap` documents each field.

    Args:
        conn: The restricted store (row factory ``sqlite3.Row``).
        principal: Whose month.
        month: ``YYYY-MM``, a month that is over.

    Returns:
        The recap; without payments the lists are empty and the money is 0 or None.
    """
    previous = finance_view.months_ending(month, 2)[0]
    days = int(monthly.month_end(month)[8:])
    accounts = coverage.spans(conn, principal)
    waiting = tuple(span.name for span in coverage.open_accounts(conn, accounts, month))
    flow = _flow(conn, principal, month)
    payments = flow.payments
    before = None if waiting else _comparable(conn, principal, accounts, previous, month)
    if not payments:
        before = None
    whole = bool(payments) and not waiting
    place = None if waiting else _place(payments, month)
    quiet = _quiet(payments, days) if whole else None
    points = _net_worth(conn, principal, month)
    by_category = before.payments if before and before.sorted and flow.sorted else None
    title = _title(flow, place, quiet, before.payments if before else None) if quiet else None
    biggest = _biggest(flow) if title == "big" else None
    return Recap(
        month=month,
        days_in_month=days,
        compared=before is not None,
        waiting=waiting,
        money_in_cents=None if waiting else flow.came_cents,
        money_out_cents=None if waiting else sum(payment.cents for payment in payments),
        payments=payments,
        moves=flow.moves,
        categories=_categories(payments, by_category),
        place=place,
        quiet=quiet,
        budgets=() if waiting or not flow.sorted else _budgets(conn, principal, month),
        net_worth=points,
        net_worth_change_cents=points[-1].cents - points[-2].cents if len(points) > 1 else None,
        title=title,
        biggest=biggest.id if biggest else None,
    )
