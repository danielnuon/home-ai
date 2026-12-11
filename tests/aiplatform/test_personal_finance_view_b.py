"""Tests for view in finance_view (spec 8.9.6)."""

import datetime as dt

from aiplatform.personal.finance_view import view
from tests.aiplatform.restricted_world import account, balance, txn, world


def test_view_month_day_days_in_month():
    """Test 1: month, day, days_in_month for Dec 10 and Feb 29 (leap)."""
    r = world()
    today = dt.date(2026, 12, 10)
    fv = view(r.conn, "me", today, budget={})
    assert fv.month == "2026-12"
    assert fv.day == 10
    assert fv.days_in_month == 31

    # Leap day: Feb 29, 2028
    today2 = dt.date(2028, 2, 29)
    fv2 = view(r.conn, "me", today2, budget={})
    assert fv2.month == "2028-02"
    assert fv2.day == 29
    assert fv2.days_in_month == 29


def test_view_budget_lines():
    """Test 2: budget lines equal budget_vs_actual."""
    r = world()
    acct_id = account(r, "me", "acct-b")
    txn(r, acct_id, "2026-12-05", -1200, category="Food")
    txn(r, acct_id, "2026-12-06", -800, category="Transport")
    budget = {"Food": 5000, "Transport": 3000}
    today = dt.date(2026, 12, 10)
    fv = view(r.conn, "me", today, budget=budget)
    from aiplatform.personal.figures import budget_vs_actual

    expected = budget_vs_actual(r.conn, "me", "2026-12", budget)
    assert len(fv.budget) == len(expected)
    for actual_line, exp_line in zip(fv.budget, expected, strict=False):
        assert actual_line.category == exp_line.category
        assert actual_line.budget_cents == exp_line.budget_cents
        assert actual_line.actual.cents == exp_line.actual.cents


def test_view_net_worth():
    """Test 3: net_worth.cents sums latest balances on or before today."""
    r = world()
    acct1 = account(r, "me", "acct-nw1")
    acct2 = account(r, "me", "acct-nw2")
    # acct1: balance 1000 on 2026-12-01
    balance(r, acct1, "2026-12-01", 1000)
    # acct2: balance 2000 on 2026-12-10 (today)
    balance(r, acct2, "2026-12-10", 2000)
    # A balance dated 2026-12-11 should NOT be counted
    balance(r, acct1, "2026-12-11", 9999)
    today = dt.date(2026, 12, 10)
    fv = view(r.conn, "me", today, budget={})
    assert fv.net_worth.cents == 3000


def test_view_net_worth_spark():
    """Test 4: net_worth_spark gives correct sparkline values."""
    r = world()
    # Account 1: balances 100 on 2026-07-31, 300 on 2026-09-30, 600 on 2026-12-05
    acct1 = account(r, "me", "acct-spark1")
    balance(r, acct1, "2026-07-31", 100)
    balance(r, acct1, "2026-09-30", 300)
    balance(r, acct1, "2026-12-05", 600)
    # Account 2: only a balance of 50 on 2026-06-15
    acct2 = account(r, "me", "acct-spark2")
    balance(r, acct2, "2026-06-15", 50)
    today = dt.date(2026, 12, 10)
    fv = view(r.conn, "me", today, budget={})
    # Months 2026-07 to 2026-12
    # 2026-07: acct1=100 (as of 07-31), acct2=50 (as of 06-15, latest <= 07-31) => 150
    # 2026-08: acct1=100 (as of 07-31), acct2=50 => 150
    # 2026-09: acct1=300 (as of 09-30), acct2=50 => 350
    # 2026-10: acct1=300 (as of 09-30), acct2=50 => 350
    # 2026-11: acct1=300 (as of 09-30), acct2=50 => 350
    # 2026-12: acct1=600 (as of 12-05), acct2=50 => 650
    assert fv.net_worth_spark == (150, 150, 350, 350, 350, 650)


def test_view_cash_flow():
    """Test 5: cash_flow has 6 entries, months 2026-07..2026-12."""
    r = world()
    acct_id = account(r, "me", "acct-cf")
    txn(r, acct_id, "2026-07-10", 1000)
    txn(r, acct_id, "2026-08-10", -500)
    txn(r, acct_id, "2026-12-01", 2000)
    today = dt.date(2026, 12, 10)
    fv = view(r.conn, "me", today, budget={})
    assert len(fv.cash_flow) == 6
    from aiplatform.personal.finance_view import months_ending

    expected_months = months_ending("2026-12", 6)
    assert expected_months == ("2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12")
    for i, cf in enumerate(fv.cash_flow):
        from aiplatform.personal.finance_view import cash_flow as cf_func

        expected = cf_func(r.conn, "me", expected_months[i])
        assert cf.month == expected.month
        assert cf.money_in.cents == expected.money_in.cents
        assert cf.money_out.cents == expected.money_out.cents


def test_view_imports():
    """Test 6: imports equals import_states."""
    r = world()
    acct_id = account(r, "me", "acct-imp")
    # Add an import batch (raw SQL since import_batches is not tracked)
    r.conn.execute(
        "INSERT INTO import_batches (id, account_id, source_file, source_sha256, "
        "format, rows_read, rows_added, rows_duplicate, imported, actor) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "batch-1",
            acct_id,
            "s.csv",
            "a" * 64,
            "csv",
            1,
            1,
            0,
            "2026-12-01",
            "import",
        ),
    )
    today = dt.date(2026, 12, 10)
    from aiplatform.personal.finance_view import import_states

    expected = import_states(r.conn, "me", today)
    fv = view(r.conn, "me", today, budget={})
    assert len(fv.imports) == len(expected)
    for actual_imp, exp_imp in zip(fv.imports, expected, strict=False):
        assert actual_imp.account_id == exp_imp.account_id
        assert actual_imp.institution == exp_imp.institution
        assert actual_imp.last4 == exp_imp.last4
        assert actual_imp.last_imported == exp_imp.last_imported
        assert actual_imp.last_file == exp_imp.last_file
        assert actual_imp.status == exp_imp.status


def test_view_no_mixing():
    """Test 7: mom's accounts, balances and transactions change nothing in me's view."""
    r = world()
    # me has nothing
    # mom has accounts, balances, transactions
    mom_acct = account(r, "mom", "mom-acct")
    txn(r, mom_acct, "2026-12-01", 999999)
    balance(r, mom_acct, "2026-12-01", 888888)
    today = dt.date(2026, 12, 10)
    fv = view(r.conn, "me", today, budget={})
    assert fv.net_worth.cents == 0
    assert len(fv.cash_flow) == 6
    for cf in fv.cash_flow:
        assert cf.money_in.cents == 0
        assert cf.money_out.cents == 0


def test_view_empty_principal():
    """Test 8: empty principal - no budget lines, zero net worth, six zero months."""
    r = world()
    today = dt.date(2026, 12, 10)
    fv = view(r.conn, "me", today, budget={})
    assert len(fv.budget) == 0
    assert fv.net_worth.cents == 0
    assert len(fv.cash_flow) == 6
    for cf in fv.cash_flow:
        assert cf.money_in.cents == 0
        assert cf.money_out.cents == 0
    assert fv.net_worth_spark == (0, 0, 0, 0, 0, 0)
