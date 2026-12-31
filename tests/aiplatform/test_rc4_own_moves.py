"""Money between one person's own accounts (rc4). Every value is made up."""

import pytest

from aiplatform.personal.store import Records
from aiplatform.personal.transfers import own_moves
from tests.aiplatform.restricted_world import account, txn, world

NOV = ("2026-11-01", "2026-11-30")


@pytest.fixture
def store() -> Records:
    """The Owner's four accounts, and one of mom's."""
    records = world()
    for name, kind in (
        ("chk", "checking"),
        ("sav", "savings"),
        ("card", "credit"),
        ("car", "loan"),
    ):
        account(records, "me", name, kind)
    account(records, "mom", "hers", "credit")
    return records


@pytest.mark.parametrize(
    ("into", "date", "payee", "category", "pairs"),
    [
        ("card", "2026-11-10", "Payment, thank you", None, True),
        ("card", "2026-11-15", "Payment, thank you", None, True),
        ("card", "2026-11-05", "Payment, thank you", None, True),
        ("card", "2026-11-16", "Payment, thank you", None, False),
        ("card", "2026-11-31", "Payment, thank you", None, False),
        ("sav", "2026-11-10", "Online TRANSFER from chk", None, True),
        ("sav", "2026-11-10", "Transfer", "transfer", True),
        ("sav", "2026-11-10", "Payroll payment", None, False),
        ("card", "2026-11-10", "Shop", None, False),
        ("card", "2026-11-10", "Payment refund", None, False),
        ("card", "2026-11-10", "Payment, thank you", "Fun", False),
        ("car", "2026-11-10", "Transfer", None, False),
        ("chk", "2026-11-09", "Transfer", None, False),
        ("hers", "2026-11-10", "Payment", None, False),
    ],
)
def test_what_makes_a_pair(  # noqa: PLR0913, PLR0917 -- one row of the table
    store: Records, into: str, date: str, payee: str, category: str | None, pairs: bool
) -> None:
    """Equal amounts aren't enough: the account or the wording has to show a move."""
    out = txn(store, "chk", "2026-11-10", -500, "Example", None)
    back = txn(store, into, date, 500, payee, category)
    assert own_moves(store.conn, "me", *NOV) == (frozenset({out, back}) if pairs else frozenset())


def test_a_refund_is_no_move(store: Records) -> None:
    """Money back for a purchase on the card doesn't hide a payment of the same amount."""
    txn(store, "card", "2026-08-12", -500, "Shop", None)
    txn(store, "chk", "2026-11-10", -500, "Dentist payment", None)
    txn(store, "card", "2026-11-10", 500, "Shop", None)
    assert own_moves(store.conn, "me", *NOV) == frozenset()


def test_a_payment_equal_to_the_only_purchase(store: Records) -> None:
    """Paying off one purchase is no refund of it, nor is money that comes back from savings."""
    txn(store, "card", "2026-11-03", -500, "Bike Shop", None)
    out = txn(store, "chk", "2026-11-10", -500, "CARD AUTOPAY", None)
    into = txn(store, "card", "2026-11-10", 500, "PAYMENT THANK YOU", None)
    assert own_moves(store.conn, "me", *NOV) == {out, into}
    txn(store, "card", "2026-11-14", -700, "Payment", None)
    again = {
        txn(store, "chk", "2026-11-15", -700, "Card", None),
        txn(store, "card", "2026-11-15", 700, "Payment", None),
    }
    assert own_moves(store.conn, "me", *NOV) == {out, into} | again
    trip = {
        txn(store, "chk", "2026-11-12", -900, "TRANSFER TO SAVINGS", None),
        txn(store, "sav", "2026-11-12", 900, "Deposit", None),
        txn(store, "sav", "2026-11-20", -900, "Withdrawal", None),
        txn(store, "chk", "2026-11-20", 900, "XFER FROM SAVINGS", None),
    }
    assert own_moves(store.conn, "me", *NOV) == {out, into} | again | trip


def test_a_card_payment_filed_under_its_own_category(store: Records) -> None:
    """It still pairs when both sides are worded as one, after those without a category."""
    txn(store, "chk", "2026-11-09", -500, "Dentist payment", "Health")
    plain = txn(store, "chk", "2026-11-11", -500, "Autopay", None)
    into = txn(store, "card", "2026-11-10", 500, "PAYMENT THANK YOU", None)
    assert own_moves(store.conn, "me", *NOV) == {plain, into}
    store.update("transactions", plain, {"category": "Transfer"}, actor="me")
    assert own_moves(store.conn, "me", *NOV) == {plain, into}
    filed = txn(store, "chk", "2026-11-20", -700, "Autopay", "Credit card payment")
    paid = txn(store, "card", "2026-11-20", 700, "Payment", None)
    txn(store, "chk", "2026-11-20", -800, "Transfer to savings", "Savings")
    txn(store, "sav", "2026-11-20", 800, "Transfer from checking", None)
    txn(store, "chk", "2026-11-20", -600, "Dentist", "Health")
    txn(store, "card", "2026-11-20", 600, "Payment", None)
    assert own_moves(store.conn, "me", *NOV) == {plain, into, filed, paid}


def test_each_side_is_used_once(store: Records) -> None:
    """The nearest day wins; a category other than transfer on the way out keeps it spending."""
    first = txn(store, "chk", "2026-11-10", -500, "Card", None)
    second = txn(store, "chk", "2026-11-11", -500, "Card", None)
    txn(store, "card", "2026-11-14", 500, "Payment, thank you", None)
    near = txn(store, "card", "2026-11-11", 500, "Payment, thank you", None)
    assert near in own_moves(store.conn, "me", *NOV)
    assert len(own_moves(store.conn, "me", *NOV)) == 4
    store.update("transactions", second, {"category": "Fun", "payee": "Cinema"}, actor="me")
    assert own_moves(store.conn, "me", *NOV) == {first, near}


def test_the_nearest_day_comes_before_the_id(store: Records) -> None:
    """Whichever of the two rows was stored first."""
    out = txn(store, "chk", "2026-11-10", -500, "Card", None)
    sides = {
        date: [txn(store, "card", date, 500, "Payment, thank you", None) for _ in range(6)]
        for date in ("2026-11-13", "2026-11-11")
    }
    assert own_moves(store.conn, "me", *NOV) == {out, min(sides["2026-11-11"])}


def test_money_between_people_is_not_a_move_of_ones_own(store: Records) -> None:
    """A linked pair is settled already."""
    out = txn(store, "chk", "2026-11-10", -500, "Mom", None)
    hers = txn(store, "hers", "2026-11-10", 500, "Gift", None)
    store.update("transactions", out, {"inter_principal_link": hers}, actor="owner")
    txn(store, "card", "2026-11-10", 500, "Payment, thank you", None)
    assert own_moves(store.conn, "me", *NOV) == frozenset()


def test_the_other_side_may_fall_in_the_next_month(store: Records) -> None:
    """Both months then see the same pair."""
    out = txn(store, "chk", "2026-11-29", -500, "Card", None)
    into = txn(store, "card", "2026-12-02", 500, "Payment, thank you", None)
    assert own_moves(store.conn, "me", *NOV) == {out, into}
    assert own_moves(store.conn, "me", "2026-12-01", "2026-12-31") == {out, into}
