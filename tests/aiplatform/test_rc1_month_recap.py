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
    """The Owner's account ``acct``, whose statements cover all of 2026 up to December."""
    records = world()
    account(records, "me", "acct")
    covered(records, "acct")
    return records


def covered(records: Records, account_id: str, first: str = "2026-01-01", gap: str = "") -> None:
    """A row that counts for nothing in each month from ``first`` on, except month ``gap``."""
    middle = [f"2026-{month:02d}-15" for month in range(1, 13)]
    for date in (first, *(day for day in middle if day > first and day[:7] != gap), "2026-12-31"):
        txn(records, account_id, date, 1, "Example", "Transfer")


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
        ("SQ *", "SQ *"),
        ("SQ **", "SQ **"),
        ("", "Unnamed"),
        ("\u202e\x00 ", "Unnamed"),
        ("a\u202eb\x00", "a b"),
        ("CVS/PHARMACY #0123", "CVS/PHARMACY"),
        ("CVS 0123", "CVS"),
        ("AT&T", "AT&T"),
        ("THE ÉTÉ BAR", "The Été Bar"),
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
    late = txn(store, "acct", "2026-11-20", -40, "SQ\u202e*CORNER\n", None)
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
    """While an account may miss part of the month, no total or claim about it is given."""
    card = account(store, "me", "card", "credit")
    store.update("accounts", card, {"last4": "0002", "institution": "Example\n Card"}, actor="me")
    budget = {"principal": "me", "category": "Food", "cents": 900, "start_month": "2026-01"}
    store.insert("budgets", budget, actor="owner")
    spend(store, "Food", 100, "10-05", "11-05", "11-06", "11-07", payee="Corner")
    whole = recap.collect(store.conn, "me", NOV)
    assert whole.waiting == () and whole.compared and whole.place and whole.quiet and whole.title
    assert (whole.money_out_cents, len(whole.budgets)) == (300, 1)
    txn(store, card, "2026-10-01", -10, "Corner", "Food")
    txn(store, card, "2026-11-12", -10, "Corner", "Food")
    found = recap.collect(store.conn, "me", NOV)
    assert found.waiting == ("Example Card ••0002",)
    assert (found.place, found.quiet, found.title, found.budgets) == (None, None, None, ())
    assert (found.compared, found.money_in_cents, found.money_out_cents) == (False, None, None)
    assert sum(row.cents for row in found.payments) == 310
    assert {row.previous_cents for row in found.categories} == {None}


@pytest.mark.parametrize(
    ("dates", "waits"),
    [
        (("01-01", "11-29"), True),  # its statement closed before the month did
        (("01-01", "11-30"), False),
        (("01-01", "10-30", "12-01"), True),  # November's statement was skipped
        (("01-01", "08-31", "12-01"), True),  # a longer gap that a later statement ends
        (("01-01",), True),  # a long gap is no proof that it is unused
        (("11-07", "12-01"), False),
        (("11-08", "12-01"), True),  # the start of the month isn't covered
        (("11-30",), True),
        (("12-01",), False),
    ],
)
def test_when_an_account_is_waited_for(store: Records, dates: tuple[str, ...], waits: bool) -> None:
    """By the dates of its rows alone."""
    account(store, "me", "card", "credit")
    for date in dates:
        txn(store, "card", f"2026-{date}", -10, "Corner", "Food")
    assert bool(recap.collect(store.conn, "me", NOV).waiting) is waits


def test_accounts_out_of_use_are_not_waited_for(store: Records) -> None:
    """One paid down to 0 and unused, or one with nothing for a year."""
    account(store, "me", "old", "credit")
    txn(store, "old", "2025-10-31", -10, "Corner", "Food")
    assert recap.collect(store.conn, "me", NOV).waiting == ()
    txn(store, "old", "2025-11-01", -10, "Corner", "Food")
    assert recap.collect(store.conn, "me", NOV).waiting == ("Bank",)
    balance(store, "old", "2026-04-01", 70)
    balance(store, "old", "2026-05-01", 0)
    assert recap.collect(store.conn, "me", NOV).waiting == ()
    txn(store, "old", "2026-09-01", -10, "Corner", "Food")
    assert recap.collect(store.conn, "me", NOV).waiting == ("Bank",)


def test_a_gap_is_no_quiet_month(store: Records) -> None:
    """By the balance before it, whatever a later statement says."""
    account(store, "me", "card", "credit")
    txn(store, "card", "2026-08-05", -900, "Shop", "Food")
    balance(store, "card", "2026-07-31", -900)
    balance(store, "card", "2026-12-31", 0)
    assert recap.collect(store.conn, "me", NOV).waiting == ("Bank",)
    balance(store, "card", "2026-08-31", 0)
    assert recap.collect(store.conn, "me", NOV).waiting == ()
    txn(store, "card", "2026-09-01", -900, "Shop", "Food")
    assert recap.collect(store.conn, "me", NOV).waiting == ("Bank",)


def test_a_balance_covers_a_month_too(store: Records) -> None:
    """A quiet account's statement holds only a balance."""
    account(store, "me", "savings", "savings")
    txn(store, "savings", "2026-10-01", 10, "Interest", "Income")
    balance(store, "savings", "2026-11-30", 500)
    assert recap.collect(store.conn, "me", NOV).waiting == ()


@pytest.mark.parametrize(
    ("first", "skipped", "compared"),
    [("2026-10-07", False, True), ("2026-10-08", False, False), ("2026-11-01", False, False),
     ("2026-09-01", True, False), ("2026-12-05", False, True)],
)  # fmt: skip
def test_the_same_accounts_must_cover_both_months(
    store: Records, first: str, skipped: bool, compared: bool
) -> None:
    """A new account, or one without a statement for the month before, stops the comparison."""
    spend(store, "Food", 100, "10-05", "11-05")
    account(store, "me", "card", "credit")
    covered(store, "card", first, gap="2026-10" if skipped else "")
    found = recap.collect(store.conn, "me", NOV)
    assert (found.waiting, found.compared) == ((), compared)


def test_paying_off_a_card_is_no_spending(store: Records) -> None:
    """The purchases are; the payment is listed as a move, on neither side of the totals."""
    account(store, "me", "card", "credit")
    covered(store, "card")
    for day in range(1, 31):
        txn(store, "card", f"2026-11-{day:02d}", -1000, f"Shop {day}", None)
    paid = txn(store, "acct", "2026-11-28", -30_000, "CARD AUTOPAY", None)
    txn(store, "card", "2026-12-01", 30_000, "PAYMENT THANK YOU", None)
    txn(store, "card", "2026-11-02", 777, "Payment from elsewhere", None)
    account(store, "me", "car", "loan")
    account(store, "me", "savings", "savings")
    for other in ("car", "savings"):
        covered(store, other, "2026-11-01")
    txn(store, "car", "2026-11-02", 888, "Payment from elsewhere", None)
    txn(store, "acct", "2026-11-03", -444, "Transfer to savings", None)
    txn(store, "savings", "2026-11-03", 444, "Transfer from checking", None)
    found = recap.collect(store.conn, "me", NOV)
    assert (found.money_in_cents, found.money_out_cents) == (0, 30_000)
    assert [move.cents for move in found.moves] == [444, 30_000]
    assert paid not in {payment.id for payment in found.payments}
    assert found.title == "full"


def test_no_title_for_an_unsorted_or_refunded_payment(store: Records) -> None:
    """Neither says that the month had one big purchase."""
    spend(store, "Food", 1, *(f"11-{day:02d}" for day in range(1, 29)))
    spend(store, None, 900, "11-05", payee="Broker")
    found = recap.collect(store.conn, "me", NOV)
    assert (found.title, found.biggest) == ("full", None)
    sofa = txn(store, "acct", "2026-11-10", -5000, "SQ *SOFA SHOP", "Home goods")
    spend(store, None, 6000, "11-11", payee="Broker")
    found = recap.collect(store.conn, "me", NOV)
    assert (found.title, found.biggest) == ("big", sofa)
    txn(store, "acct", "2026-11-09", 5000, "Sofa Shop", None)
    txn(store, "acct", "2026-11-12", 5000, "Other Shop", None)
    account(store, "mom", "hers")
    txn(store, "hers", "2026-11-12", 5000, "Sofa Shop", None)
    assert recap.collect(store.conn, "me", NOV).title == "big"
    txn(store, "acct", "2026-12-02", 5000, "Sofa Shop", None)
    assert recap.collect(store.conn, "me", NOV).title == "full"


def test_unsorted_payments_hide_what_needs_categories(store: Records) -> None:
    """A budget can't be held, nor a category compared, while a payment has none."""
    budget = {"principal": "me", "category": "Food", "cents": 900, "start_month": "2026-01"}
    store.insert("budgets", budget, actor="owner")
    spend(store, "Food", 100, "10-05", "11-05")
    spend(store, None, 100, "11-06")
    found = recap.collect(store.conn, "me", NOV)
    assert (found.compared, found.budgets) == (True, ())
    assert {row.previous_cents for row in found.categories} == {None}
    december = recap.collect(store.conn, "me", "2026-12")
    assert (december.compared, december.quiet) == (False, None)
    spend(store, "Food", 100, "12-05")
    december = recap.collect(store.conn, "me", "2026-12")
    assert (december.compared, len(december.budgets)) == (True, 1)
    assert december.categories[0].previous_cents is None


def test_checks_cash_and_people_are_no_places(store: Records) -> None:
    """Payments that only share a way of paying aren't visits."""
    for payee in ("CHECK 1023", "VENMO *JANE DOE", "ATM WITHDRAWAL 004512", "ZELLE TO JOHN", ""):
        spend(store, "Other", 10, *(f"11-{day:02d}" for day in range(1, 11)), payee=payee or " ")
    assert recap.collect(store.conn, "me", NOV).place is None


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
    """Back to the first month that lacks a balance or has other accounts."""
    for month, cents in ((3, 1), (5, 40), (6, 50), (7, 60), (8, 70), (9, 80), (10, 90), (11, 150)):
        balance(store, "acct", f"2026-{month:02d}-10", cents)
    found = recap.collect(store.conn, "me", NOV)
    assert [end.cents for end in found.net_worth] == [50, 60, 70, 80, 90, 150]
    assert (found.net_worth[-1], found.net_worth_change_cents) == (MonthEnd(NOV, 150), 60)
    account(store, "mom", "hers")
    balance(store, "hers", "2026-11-10", 7)
    assert recap.collect(store.conn, "me", NOV) == found
    account(store, "me", "savings")
    balance(store, "savings", "2026-10-15", 9000)
    found = recap.collect(store.conn, "me", NOV)
    assert (found.net_worth, found.net_worth_change_cents) == ((), None)
    balance(store, "savings", "2026-11-15", 9100)
    found = recap.collect(store.conn, "me", NOV)
    assert [end.cents for end in found.net_worth] == [9090, 9250]
    assert found.net_worth_change_cents == 160
    assert len(recap.collect(store.conn, "me", "2026-06").net_worth) == 2


def test_net_worth_needs_every_account(store: Records) -> None:
    """One whose statements never give a balance would be left out unseen."""
    account(store, "me", "card", "credit")
    balance(store, "card", "2026-10-31", -100)
    balance(store, "card", "2026-11-30", -200)
    found = recap.collect(store.conn, "me", NOV)
    assert (found.net_worth, found.net_worth_change_cents) == ((), None)


def test_net_worth_after_an_account_is_emptied(store: Records) -> None:
    """At 0 it needs no newer balance; a new account makes no change."""
    balance(store, "acct", "2026-10-31", 100)
    balance(store, "acct", "2026-11-01", 0)
    account(store, "me", "savings")
    balance(store, "savings", "2026-11-15", 9000)
    found = recap.collect(store.conn, "me", NOV)
    assert (found.net_worth, found.net_worth_change_cents) == ((MonthEnd(NOV, 9000),), None)
    balance(store, "savings", "2026-12-15", 9500)
    assert recap.collect(store.conn, "me", "2026-12").net_worth_change_cents == 500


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
    flow = recap._Flow(0, month, (), frozenset())
    assert recap._title(flow, place, quiet, earlier) == title


def test_an_empty_month(store: Records) -> None:
    """No payments: nothing is named or compared."""
    found = recap.collect(store.conn, "me", NOV)
    assert (found.payments, found.categories, found.place, found.title) == ((), (), None, None)
    assert (found.money_in_cents, found.money_out_cents, found.net_worth) == (0, 0, ())
    assert (found.quiet, found.compared) == (None, False)
    assert found.net_worth_change_cents is None
