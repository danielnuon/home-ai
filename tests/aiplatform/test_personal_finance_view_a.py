"""Tests for months_ending and cash_flow in finance_view."""

from aiplatform.personal.finance_view import cash_flow, months_ending
from tests.aiplatform.restricted_world import account, txn, world

# --- Part 1: months_ending tests ---


def test_months_ending_three():
    """months_ending("2026-02", 3) is ("2025-12", "2026-01", "2026-02")."""
    result = months_ending("2026-02", 3)
    assert result == ("2025-12", "2026-01", "2026-02")


def test_months_ending_one():
    """Count 1 gives the month alone."""
    result = months_ending("2026-02", 1)
    assert result == ("2026-02",)


def test_months_ending_thirteen():
    """months_ending("2026-12", 13)[0] is "2025-12"."""
    result = months_ending("2026-12", 13)
    assert result[0] == "2025-12"
    assert result[-1] == "2026-12"


# --- Part 2: cash_flow tests ---


def test_cash_flow_money_in():
    """In: +300000 and +5000 in 2026-11 give money_in.cents 305000."""
    r = world()
    acct_id = account(r, "me", "acct-a")
    id1 = txn(r, acct_id, "2026-11-15", 300000)
    id2 = txn(r, acct_id, "2026-11-20", 5000)
    cf = cash_flow(r.conn, "me", "2026-11")
    assert cf.money_in.cents == 305000
    assert cf.money_in.formula == "sum of 2 payments in"
    assert cf.money_in.sources == tuple(sorted(f"transactions:{id}" for id in (id1, id2)))


def test_cash_flow_money_out():
    """Out: -1200 and -800 give money_out.cents 2000."""
    r = world()
    acct_id = account(r, "me", "acct-b")
    txn(r, acct_id, "2026-11-10", -1200)
    txn(r, acct_id, "2026-11-25", -800)
    cf = cash_flow(r.conn, "me", "2026-11")
    assert cf.money_out.cents == 2000
    assert cf.money_out.formula == "sum of 2 payments out"


def test_cash_flow_excluded_date():
    """Excluded: 2026-10-31 and 2026-12-01 should not appear in 2026-11."""
    r = world()
    acct_id = account(r, "me", "acct-c")
    txn(r, acct_id, "2026-10-31", 1000)
    txn(r, acct_id, "2026-12-01", 1000)
    cf = cash_flow(r.conn, "me", "2026-11")
    assert cf.money_in.cents == 0
    assert cf.money_out.cents == 0


def test_cash_flow_excluded_linked():
    """A linked pair (me -500, mom +500) should be excluded."""
    r = world()
    acct_me = account(r, "me", "acct-d")
    acct_mom = account(r, "mom", "acct-m")
    id_me = txn(r, acct_me, "2026-11-05", -500)
    id_mom = txn(r, acct_mom, "2026-11-05", 500)
    with r.transaction():
        r.update("transactions", id_me, {"inter_principal_link": id_mom}, actor="t")
        r.update("transactions", id_mom, {"inter_principal_link": id_me}, actor="t")
    cf = cash_flow(r.conn, "me", "2026-11")
    assert cf.money_in.cents == 0
    assert cf.money_out.cents == 0


def test_cash_flow_excluded_transfer_category():
    """Categories 'Transfer' and 'TRANSFER' should be excluded."""
    r = world()
    acct_id = account(r, "me", "acct-e")
    txn(r, acct_id, "2026-11-01", 1000, category="Transfer")
    txn(r, acct_id, "2026-11-02", -500, category="TRANSFER")
    cf = cash_flow(r.conn, "me", "2026-11")
    assert cf.money_in.cents == 0
    assert cf.money_out.cents == 0


def test_cash_flow_mom_not_for_me():
    """Mom's transactions never count for me."""
    r = world()
    acct_mom = account(r, "mom", "acct-mom")
    txn(r, acct_mom, "2026-11-10", 9999)
    cf = cash_flow(r.conn, "me", "2026-11")
    assert cf.money_in.cents == 0
    assert cf.money_out.cents == 0


def test_cash_flow_empty_principal():
    """A principal with nothing gives zero figures with no sources."""
    r = world()
    cf = cash_flow(r.conn, "dad", "2026-11")
    assert cf.money_in.cents == 0
    assert cf.money_in.sources == ()
    assert cf.money_out.cents == 0
    assert cf.money_out.sources == ()
