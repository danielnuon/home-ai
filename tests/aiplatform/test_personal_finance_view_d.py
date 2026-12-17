"""Tests for cash-flow figure rows, malformed ids and categories in finance_view (fv3b)."""

import datetime as dt
import types

import pytest

from aiplatform.personal import store
from aiplatform.personal.finance_view import budget_figure_id, figure_rows
from tests.aiplatform.restricted_world import account, txn, world

TODAY = dt.date(2026, 12, 10)


def test_cash_rows_in_then_out():
    """A cash figure lists money in then money out; cents are in minus out."""
    r = world()
    a = account(r, "me", "acct-a")
    pay = txn(r, a, "2026-11-01", 300000, payee="Payroll", category="Income")
    rent = txn(r, a, "2026-11-03", -120000, payee="Landlord", category="Rent")
    fr = figure_rows(r.conn, "me", "cash-2026-11", TODAY, budget={})
    assert fr is not None
    assert fr.title == "Cash flow 2026-11"
    assert fr.formula == "money in minus money out"
    assert fr.cents == 180000
    assert [row.id for row in fr.rows] == [f"transactions:{pay}", f"transactions:{rent}"]


def test_cash_rows_when_money_in_ids_sort_after_money_out(monkeypatch: pytest.MonkeyPatch):
    """Regression: an in-row id sorting after an out-row id used to raise FigureError."""
    r = world()
    a = account(r, "me", "acct-a")
    real = store.uuid
    for row_id, cents in (("z1", 5000), ("b2", -2000)):  # money in, then money out
        ids = iter([row_id])

        def uuid4(ids=ids):
            return types.SimpleNamespace(hex=next(ids, None) or real.uuid4().hex)

        monkeypatch.setattr(store, "uuid", types.SimpleNamespace(uuid4=uuid4))
        txn(r, a, "2026-11-02", cents)
    monkeypatch.setattr(store, "uuid", real)
    fr = figure_rows(r.conn, "me", "cash-2026-11", TODAY, budget={})
    assert fr is not None
    assert fr.cents == 3000
    assert [row.id for row in fr.rows] == ["transactions:z1", "transactions:b2"]


@pytest.mark.parametrize(
    "figure_id",
    [
        "cash-2026-05",  # outside the page's months
        "cash-2026-13",
        "cash-",
        "cash-2026-1",
        "budget-zz",  # not hex
        "budget-ff",  # not UTF-8
        "budget-",  # empty category
        budget_figure_id("Travel"),  # no budget line
        "net-worth-x",
        "",
    ],
)
def test_malformed_or_unknown_ids_are_none(figure_id: str):
    """Ids Brain could send that name no figure return None rather than raising."""
    r = world()
    a = account(r, "me", "acct-a")
    txn(r, a, "2026-12-01", -500, category="Food")
    assert figure_rows(r.conn, "me", figure_id, TODAY, budget={"Food": 1000}) is None


def test_categories_are_the_principals_only_sorted():
    """Categories are distinct, sorted, non-null and never another principal's."""
    r = world()
    me = account(r, "me", "acct-me")
    mom = account(r, "mom", "acct-mom")
    txn(r, me, "2026-12-01", -100, category="Food")
    txn(r, me, "2026-12-02", -100, category="Bills")
    txn(r, me, "2026-12-03", -100, category="Food")
    txn(r, me, "2026-12-04", -100)
    txn(r, mom, "2026-12-04", -100, category="Garden")
    fr = figure_rows(r.conn, "me", "net-worth", TODAY, budget={})
    assert fr is not None
    assert fr.categories == ("Bills", "Food")


def test_another_principals_rows_never_appear():
    """Mom's Food payment is not in my Food rows or my cash rows."""
    r = world()
    me = account(r, "me", "acct-me")
    mom = account(r, "mom", "acct-mom")
    mine = txn(r, me, "2026-12-01", -700, category="Food")
    txn(r, mom, "2026-12-01", -900, category="Food")
    for fid in (budget_figure_id("Food"), "cash-2026-12"):
        fr = figure_rows(r.conn, "me", fid, TODAY, budget={"Food": 1000})
        assert fr is not None
        assert [row.id for row in fr.rows] == [f"transactions:{mine}"]
        assert fr.cents in {700, -700}
