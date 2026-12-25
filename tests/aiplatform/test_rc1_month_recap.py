"""The figures behind Finance's monthly recap (rc1). Every name and amount is made up."""

from dataclasses import replace

import pytest

from aiplatform.personal import recap
from aiplatform.personal.recap import CategoryTotal, MonthEnd, Payment, Place, QuietDays
from aiplatform.personal.store import Records
from tests.aiplatform.restricted_world import account, balance, txn, world

NOV = "2026-11"


@pytest.fixture
def store() -> Records:
    """The Owner's account ``acct``; the tests add what they need."""
    records = world()
    account(records, "me", "acct")
    return records


def spend(records: Records, category: str | None, cents: int, *dates: str, payee: str = "") -> None:
    """One payment out on each date (``MM-DD`` in 2026), at a place of its own unless named."""
    for date in dates:
        txn(records, "acct", f"2026-{date}", -cents, payee or f"Shop {category} {date}", category)


@pytest.mark.parametrize(
    ("payee", "name"),
    [
        ("Blue Door Coffee", "Blue Door Coffee"),
        ("  Blue   Door\tCoffee ", "Blue Door Coffee"),
        ("SQ *BLUE DOOR COFFEE", "Blue Door Coffee"),
        ("Tst* Blue Door Coffee 0042", "Blue Door Coffee"),
        ("PAYPAL *PINE & PAPER", "Pine & Paper"),
        ("FERNHILL MARKET #12B", "Fernhill Market"),
        ("BOOKS MKTPL*2K4AB1", "Books Mktpl"),
        ("STUDIO 54", "Studio 54"),
        ("365 Pantry", "365 Pantry"),
        ("SQUARE DEAL", "Square Deal"),
        ("*1234", "*1234"),
        ("SQ *", "Sq *"),
        ("Joe's DINER", "Joe's DINER"),
        ("JOE'S DINER", "Joe's Diner"),
    ],
)
def test_a_place_has_one_name(payee: str, name: str) -> None:
    """Prefixes, references and store numbers go; a name is never empty."""
    assert recap.place_name(payee) == name


def test_only_the_principals_own_spending_counts(store: Records) -> None:
    """Transfers, money between principals, other people and other months stay out."""
    account(store, "mom", "hers")
    txn(store, "hers", "2026-11-03", -900, "Shop", "Food")
    spend(store, "Food", 250, "10-31", "12-01")
    spend(store, "Transfer", 5000, "11-04")
    gift = txn(store, "acct", "2026-11-05", -700, "Mom", "Gifts")
    got = txn(store, "hers", "2026-11-05", 700, "Gift", None)
    store.update("transactions", gift, {"inter_principal_link": got}, actor="owner")
    store.update("transactions", got, {"inter_principal_link": gift}, actor="owner")
    txn(store, "acct", "2026-11-01", 100_000, "Pay", "Income")
    late = txn(store, "acct", "2026-11-20", -40, "SQ *CORNER", None)
    early = txn(store, "acct", "2026-11-02", -60, "Corner", "Food")
    found = recap.collect(store.conn, "me", NOV)
    assert found.payments == (
        Payment(early, 2, "Corner", "Corner", "Food", 60),
        Payment(late, 20, "SQ *CORNER", "Corner", "uncategorized", 40),
    )
    assert (found.money_in_cents, found.money_out_cents) == (100_000, 100)
    assert (found.month, found.days_in_month) == (NOV, 30)


def test_categories_against_the_month_before(store: Records) -> None:
    """Housing keeps its amount but takes no place in the earlier ranking."""
    spend(store, "Rent", 1000, "10-01", "11-01")
    spend(store, "Food", 300, "10-05")
    spend(store, "Fun", 100, "10-06")
    spend(store, "Books", 100, "11-06")
    spend(store, "Food", 50, "11-05", "11-07")
    found = recap.collect(store.conn, "me", NOV)
    assert found.compared
    assert found.categories == (
        CategoryTotal("Rent", 1000, 1000, None, True),
        CategoryTotal("Books", 100, 0, None, False),
        CategoryTotal("Food", 100, 300, 1, False),
        CategoryTotal("Fun", 0, 100, 2, False),
    )


def test_a_first_month_compares_nothing(store: Records) -> None:
    """Without a month before there is no change to show, but everything else is there."""
    spend(store, "Food", 100, "11-05")
    found = recap.collect(store.conn, "me", NOV)
    assert not found.compared
    assert found.categories == (CategoryTotal("Food", 100, None, None, False),)
    assert found.title == "big"


def test_a_missing_statement_leaves_guesses_out(store: Records) -> None:
    """An account in use without a statement: no comparison, place, quiet days or title."""
    card = account(store, "me", "card", "credit")
    store.update("accounts", card, {"last4": "0002", "institution": "Example\n Card"}, actor="me")
    spend(store, "Food", 100, "10-05", "11-05", "11-06", "11-07", payee="Corner")
    balance(store, "acct", "2026-10-31", 500)
    balance(store, "acct", "2026-11-30", 900)
    whole = recap.collect(store.conn, "me", NOV)
    assert whole.waiting == () and whole.compared and whole.place and whole.quiet and whole.title
    assert whole.net_worth_change_cents == 400
    txn(store, card, "2026-10-01", -10, "Corner", "Food")
    found = recap.collect(store.conn, "me", NOV)
    assert found.waiting == ("Example Card ••0002",)
    assert (found.place, found.quiet, found.title) == (None, None, None)
    assert (found.compared, found.net_worth_change_cents) == (False, None)
    assert found.money_out_cents == 300


def test_an_account_out_of_use_is_not_waited_for(store: Records) -> None:
    """Three months without a payment: the account no longer holds anything back."""
    account(store, "me", "old")
    txn(store, "old", "2026-08-31", -10, "Corner", "Food")
    txn(store, "old", "2026-12-01", -10, "Corner", "Food")
    spend(store, "Food", 100, "11-05")
    assert recap.collect(store.conn, "me", NOV).waiting == ()


def test_a_gap_in_the_month_before_stops_the_comparison(store: Records) -> None:
    """The month itself is whole, so only the comparison goes."""
    card = account(store, "me", "card", "credit")
    txn(store, card, "2026-09-09", -10, "Corner", "Food")
    txn(store, card, "2026-11-09", -10, "Corner", "Food")
    spend(store, "Food", 100, "10-05", "11-05")
    found = recap.collect(store.conn, "me", NOV)
    assert (found.waiting, found.compared) == ((), False)
    assert found.quiet is not None


def test_the_most_visited_place(store: Records) -> None:
    """Days count, not payments; spelling doesn't; a tie goes to the most spent."""
    spend(store, "Food", 10, "11-07", "11-07", "11-14", "11-21", payee="SQ *CORNER 0042")
    spend(store, "Food", 10, "11-10", payee="corner")
    spend(store, "Food", 20, "11-01", "11-02", "11-03", payee="Market")
    spend(store, "Food", 1, *(["11-04"] * 9), payee="Kiosk")
    found = recap.collect(store.conn, "me", NOV)
    assert found.place == Place("Corner", 4, 50, 5)
    spend(store, "Food", 20, "11-17", payee="Market")
    # Two Tuesdays (3 and 17) among four days.
    assert recap.collect(store.conn, "me", NOV).place == Place("Market", 4, 80, 1)


def test_no_place_without_enough_visits(store: Records) -> None:
    """Two visits make no favourite; three on three weekdays have no favourite day."""
    spend(store, "Food", 10, "11-02", "11-03", payee="Corner")
    assert recap.collect(store.conn, "me", NOV).place is None
    spend(store, "Food", 10, "11-04", payee="Corner")
    assert recap.collect(store.conn, "me", NOV).place == Place("Corner", 3, 30, None)


def test_days_without_a_payment(store: Records) -> None:
    """The first of two equal runs is the one named; the month's edges count."""
    busy = [f"11-{day:02d}" for day in range(1, 31) if day not in {1, 2, 9, 29, 30}]
    spend(store, "Food", 10, *busy)
    found = recap.collect(store.conn, "me", NOV)
    assert found.quiet == QuietDays((1, 2, 9, 29, 30), 2, 2)
    assert [row.day for row in found.payments] == sorted(row.day for row in found.payments)
    spend(store, "Food", 10, "11-01", "11-02", "11-09", "11-29", "11-30")
    assert recap.collect(store.conn, "me", NOV).quiet == QuietDays((), 0, None)


def test_budgets_largest_first(store: Records) -> None:
    """Categories without a budget, and transfers, are not on the budget card."""
    for category, cents in (("Fun", 100), ("Food", 300), ("Books", 100), ("Transfer", 900)):
        values = {"principal": "me", "category": category, "cents": cents, "start_month": NOV}
        store.insert("budgets", values, actor="owner")
    spend(store, "Food", 310, "11-05")
    spend(store, "Pets", 10, "11-05")
    found = recap.collect(store.conn, "me", NOV).budgets
    assert [(line.category, line.budget_cents, line.cents) for line in found] == [
        ("Food", 300, 310),
        ("Books", 100, 0),
        ("Fun", 100, 0),
    ]


def test_net_worth_over_six_months(store: Records) -> None:
    """Month-ends before the first balance are left out; a new account is not a gain."""
    balance(store, "acct", "2026-09-10", 100)
    balance(store, "acct", "2026-11-30", 150)
    found = recap.collect(store.conn, "me", NOV)
    assert found.net_worth == (
        MonthEnd("2026-09", 100),
        MonthEnd("2026-10", 100),
        MonthEnd("2026-11", 150),
    )
    assert found.net_worth_change_cents == 50
    account(store, "me", "savings")
    balance(store, "savings", "2026-11-15", 9000)
    found = recap.collect(store.conn, "me", NOV)
    assert found.net_worth[-1] == MonthEnd("2026-11", 9150)
    assert found.net_worth_change_cents is None
    for month in range(1, 6):
        balance(store, "acct", f"2026-{month:02d}-01", 1)
    assert [end.month for end in recap.collect(store.conn, "me", NOV).net_worth] == [
        f"2026-{month:02d}" for month in range(6, 12)
    ]


def payment(day: int, cents: int, category: str = "Food") -> Payment:
    """A payment for the title rules."""
    return Payment(f"t{day}", day, "Shop", "Shop", category, cents)


BUSY = QuietDays(tuple(range(9)), 3, 3)
CORNER = Place("Corner", 9, 90, None)


@pytest.mark.parametrize(
    ("housing", "biggest", "place", "quiet", "before", "title"),
    [
        (0, 20, CORNER, BUSY, None, "big"),
        (0, 19, CORNER, BUSY, None, "regular"),
        (0, 19, replace(CORNER, visits=8), QuietDays(tuple(range(10)), 3, 3), 100, "quiet"),
        (0, 19, None, BUSY, 105, "steady"),
        (0, 19, None, BUSY, 96, "steady"),
        (0, 19, None, BUSY, 106, "full"),
        (0, 19, None, BUSY, 95, "full"),
        (0, 19, None, BUSY, None, "full"),
        (60, 19, None, BUSY, None, "full"),
    ],
)
def test_the_title_rules(  # noqa: PLR0913, PLR0917 -- one row of the table
    housing: int,
    biggest: int,
    place: Place | None,
    quiet: QuietDays,
    before: int | None,
    title: str,
) -> None:
    """Payments of 100 in all; the first rule that fits wins, and housing is never the big one."""
    left = 100 - housing - biggest
    small = [payment(day, 1) for day in range(1, left + 1)]
    month = (payment(30, biggest), *small)
    if housing:
        month = (payment(31, housing, "RENT"), *month)
    earlier = None if before is None else (payment(1, before),)
    assert recap._title(month, place, quiet, earlier) == title


def test_an_empty_month(store: Records) -> None:
    """No payments: nothing is named or compared."""
    found = recap.collect(store.conn, "me", NOV)
    assert (found.payments, found.categories, found.place, found.title) == ((), (), None, None)
    assert (found.money_in_cents, found.money_out_cents, found.net_worth) == (0, 0, ())
    assert found.net_worth_change_cents is None
