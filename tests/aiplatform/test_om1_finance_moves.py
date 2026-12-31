"""Finance doesn't count the same money twice (om1). Every value is made up."""

import pytest

from aiplatform.personal import recap
from aiplatform.personal.figures import UNCATEGORIZED, counted_rows, spending_by_category
from aiplatform.personal.finance_view import cash_flow
from aiplatform.personal.monthly import collect
from aiplatform.personal.store import Records
from tests.aiplatform.restricted_world import account, txn, world

MONTH = "2026-11"


@pytest.fixture
def store() -> Records:
    """The Owner's checking account, savings, card and loan."""
    records = world()
    for name, kind in (
        ("chk", "checking"),
        ("sav", "savings"),
        ("card", "credit"),
        ("car", "loan"),
    ):
        account(records, "me", name, kind)
    return records


def _spending(store: Records) -> dict[str, int]:
    figures = spending_by_category(store.conn, "me", MONTH)
    return {name: figure.cents for name, figure in figures.items()}


def _flow(store: Records) -> tuple[int, int]:
    flow = cash_flow(store.conn, "me", MONTH)
    return flow.money_in.cents, flow.money_out.cents


def test_paying_off_an_imported_card_counts_once(store: Records) -> None:
    """The purchase is the spending; both sides of the payment are left out everywhere."""
    bought = txn(store, "card", "2026-11-03", -30000, "Shop", "Food")
    txn(store, "chk", "2026-11-20", -30000, "Card autopay")
    txn(store, "card", "2026-11-21", 30000, "Payment, thank you")
    assert _spending(store) == {"Food": 30000}
    assert _flow(store) == (0, 30000)
    assert [row["id"] for row in counted_rows(store.conn, "me", MONTH)] == [bought]
    assert collect(store.conn, "me", MONTH).uncategorized == 0
    assert recap.collect(store.conn, "me", MONTH).money_out_cents in {None, 30000}


def test_a_payment_paired_across_the_month_end(store: Records) -> None:
    """The side in the next month still marks this one as a move."""
    txn(store, "chk", "2026-11-30", -5000, "Transfer to sav")
    txn(store, "sav", "2026-12-05", 5000, "Transfer from chk")
    assert (_spending(store), _flow(store)) == ({}, (0, 0))


@pytest.mark.parametrize("name", ["transfer", "Transfer", "TRANSFER"])
def test_the_transfer_category_is_not_spending(store: Records, name: str) -> None:
    """However it is spelled, and even without the other side."""
    txn(store, "chk", "2026-11-10", -50000, "Example", name)
    assert (_spending(store), _flow(store)) == ({}, (0, 0))


@pytest.mark.parametrize(("account_id", "came"), [("chk", 700), ("card", 0), ("car", 0)])
def test_money_arriving_on_a_debt_is_no_income(store: Records, account_id: str, came: int) -> None:
    """A refund on a card or a payment to a loan isn't money in."""
    txn(store, account_id, "2026-11-10", 700, "Example")
    assert _flow(store) == (came, 0)


def test_equal_amounts_alone_still_count(store: Records) -> None:
    """Without a word that shows a move, both sides stay, and so does a loan payment."""
    loan = txn(store, "chk", "2026-11-12", -900, "Loan payment")
    came = txn(store, "sav", "2026-11-10", 500, "Other")
    paid = txn(store, "chk", "2026-11-09", -500, "Example")
    txn(store, "car", "2026-11-12", 900, "Payment")
    assert (_spending(store), _flow(store)) == ({UNCATEGORIZED: 1400}, (500, 1400))
    assert collect(store.conn, "me", MONTH).uncategorized == 2
    assert [row["id"] for row in counted_rows(store.conn, "me", MONTH)] == [paid, came, loan]
