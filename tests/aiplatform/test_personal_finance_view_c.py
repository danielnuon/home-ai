"""Tests for figure_rows in finance_view (spec fv3a)."""

import datetime as dt

from aiplatform.personal.finance_view import (
    SourceLine,
    budget_figure_id,
    figure_rows,
)
from tests.aiplatform.restricted_world import account, balance, txn, world

# --- Part 1: budget_figure_id and budget rows ---


def test_budget_figure_id_food():
    """budget_figure_id('Food') is 'budget-466f6f64'."""
    assert budget_figure_id("Food") == "budget-466f6f64"


def test_budget_figure_id_roundtrip():
    """A category 'Café & bar' round-trips through budget_figure_id."""
    cat = "Café & bar"
    fid = budget_figure_id(cat)
    assert fid.startswith("budget-")
    hex_part = fid[len("budget-") :]
    decoded = bytes.fromhex(hex_part).decode()
    assert decoded == cat


def test_budget_rows_two_food_payments():
    """Two Food payments in December: cents, text, category, account."""
    r = world()
    acct_id = account(r, "me", "acct-a")
    txn(r, acct_id, "2026-12-05", -1200, payee="Shop A", category="Food")
    txn(r, acct_id, "2026-12-06", -800, payee="Shop B", category="Food")
    today = dt.date(2026, 12, 10)
    budget = {"Food": 50000}
    fid = budget_figure_id("Food")
    fr = figure_rows(r.conn, "me", fid, today, budget=budget)
    assert fr is not None
    assert fr.figure_id == fid
    assert fr.title == "Food spending 2026-12"
    assert fr.cents == 2000
    assert len(fr.rows) == 2
    for row in fr.rows:
        assert isinstance(row, SourceLine)
        assert row.category == "Food"
        assert row.account == "Bank"
    # Check text = payee and cents = stored (negative)
    texts = {row.text for row in fr.rows}
    assert texts == {"Shop A", "Shop B"}
    centses = {row.cents for row in fr.rows}
    assert centses == {-1200, -800}


def test_budget_rows_with_last4():
    """After setting last4, account shows 'Bank 1234'."""
    r = world()
    acct_id = account(r, "me", "acct-a")
    txn(r, acct_id, "2026-12-05", -1200, payee="Shop", category="Food")
    r.update("accounts", "acct-a", {"last4": "1234"}, actor="o")
    today = dt.date(2026, 12, 10)
    budget = {"Food": 50000}
    fid = budget_figure_id("Food")
    fr = figure_rows(r.conn, "me", fid, today, budget=budget)
    assert fr is not None
    assert len(fr.rows) == 1
    assert fr.rows[0].account == "Bank 1234"


# --- Part 2: net-worth rows ---


def test_net_worth_rows():
    """net-worth rows: text 'Balance', category None, day = as_of."""
    r = world()
    acct_id = account(r, "me", "acct-nw")
    balance(r, acct_id, "2026-12-01", 5000)
    today = dt.date(2026, 12, 10)
    fr = figure_rows(r.conn, "me", "net-worth", today, budget={})
    assert fr is not None
    assert fr.figure_id == "net-worth"
    assert len(fr.rows) == 1
    row = fr.rows[0]
    assert row.text == "Balance"
    assert row.category is None
    assert row.day == "2026-12-01"


# --- Part 3: unknown figure id ---


def test_unknown_figure_id():
    """'nope' returns None."""
    r = world()
    today = dt.date(2026, 12, 10)
    result = figure_rows(r.conn, "me", "nope", today, budget={})
    assert result is None
