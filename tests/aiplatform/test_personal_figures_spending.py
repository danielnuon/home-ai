"""Tests for spending_by_category and budget_vs_actual (spec 20.9, 25.2)."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.figures import (
    UNCATEGORIZED,
    Figure,
    FigureError,
    budget_vs_actual,
    spending_by_category,
)
from tests.aiplatform.restricted_world import account, txn, world


def _make_spending_data(r, principal, month, entries):
    """Insert transactions and return (acct_id, list of (id, cents, category)).

    entries: list of (date, cents, category) where cents < 0 for spending.
    """
    acct_id = account(r, principal, f"acct_{principal}")
    results = []
    for date, cents, category in entries:
        tid = txn(r, acct_id, date, cents, category=category)
        results.append((tid, cents, category))
    return acct_id, results


def _independent_spending(entries):
    """Compute expected spending from raw entries (cents < 0 only).

    Returns dict of category -> (total_cents, list of ids).
    """
    cats: dict[str, list[tuple[str, int]]] = {}
    for tid, cents, category in entries:
        if cents >= 0:
            continue
        cat = category if category is not None else UNCATEGORIZED
        cats.setdefault(cat, []).append((tid, -cents))
    return cats


class TestSpendingByCategory:
    """Tests 1-7 for spending_by_category."""

    def test_two_categories_three_payments(self):
        """Test 1: Two categories, three payments for me in 2026-11."""
        r = world()
        _acct_id, results = _make_spending_data(
            r,
            "me",
            "2026-11",
            [
                ("2026-11-05", -3000, "Groceries"),
                ("2026-11-10", -5000, "Groceries"),
                ("2026-11-15", -2000, "Transport"),
            ],
        )
        result = spending_by_category(r.conn, "me", "2026-11")

        groc = result["Groceries"]
        assert groc.cents == 8000
        assert groc.label == "Groceries spending 2026-11"
        assert groc.formula == "sum of 2 payments out"
        assert groc.principal == "me"
        assert groc.sources == tuple(
            sorted(f"transactions:{tid}" for tid, _, cat in results if cat == "Groceries")
        )

        trans = result["Transport"]
        assert trans.cents == 2000
        assert trans.label == "Transport spending 2026-11"
        assert trans.formula == "sum of 1 payments out"
        assert trans.principal == "me"
        assert trans.sources == tuple(
            sorted(f"transactions:{tid}" for tid, _, cat in results if cat == "Transport")
        )

        assert set(result.keys()) == {"Groceries", "Transport"}

    def test_income_not_spending(self):
        """Test 2: Income (positive amounts) is not spending."""
        r = world()
        _acct_id, _results = _make_spending_data(
            r,
            "me",
            "2026-11",
            [
                ("2026-11-05", 5000, "Income"),
                ("2026-11-10", -3000, "Groceries"),
            ],
        )
        result = spending_by_category(r.conn, "me", "2026-11")
        assert "Income" not in result
        assert "Groceries" in result
        assert result["Groceries"].cents == 3000

    def test_month_boundary(self):
        """Test 3: Another month (2026-10-31, 2026-12-01) is left out."""
        r = world()
        _acct_id, results = _make_spending_data(
            r,
            "me",
            "2026-11",
            [
                ("2026-10-31", -1000, "Oct"),
                ("2026-11-01", -2000, "Nov"),
                ("2026-11-30", -3000, "Nov"),
                ("2026-12-01", -4000, "Dec"),
            ],
        )
        result = spending_by_category(r.conn, "me", "2026-11")
        assert "Oct" not in result
        assert "Dec" not in result
        assert "Nov" in result
        assert result["Nov"].cents == 5000
        nov_ids = {tid for tid, cents, cat in results if cat == "Nov"}
        assert set(result["Nov"].sources) == {f"transactions:{tid}" for tid in nov_ids}

    def test_principal_separation(self):
        """Test 4: mom's payments never appear in me's figures and the reverse."""
        r = world()
        _me_acct, me_results = _make_spending_data(
            r,
            "me",
            "2026-11",
            [
                ("2026-11-05", -3000, "Groceries"),
            ],
        )
        _mom_acct, mom_results = _make_spending_data(
            r,
            "mom",
            "2026-11",
            [
                ("2026-11-10", -5000, "Groceries"),
            ],
        )
        me_result = spending_by_category(r.conn, "me", "2026-11")
        mom_result = spending_by_category(r.conn, "mom", "2026-11")

        assert me_result["Groceries"].cents == 3000
        assert mom_result["Groceries"].cents == 5000
        me_ids = {tid for tid, _, _ in me_results}
        mom_ids = {tid for tid, _, _ in mom_results}
        for src in me_result["Groceries"].sources:
            assert src.split(":")[1] in me_ids
        for src in mom_result["Groceries"].sources:
            assert src.split(":")[1] in mom_ids

    def test_inter_principal_link_excluded(self):
        """Test 5: A transaction with inter_principal_link set is left out on both sides."""
        r = world()
        me_acct = account(r, "me", "me_acct")
        mom_acct = account(r, "mom", "mom_acct")

        me_txn_id = txn(r, me_acct, "2026-11-05", -5000, "Transfer", category="Transfer")
        mom_txn_id = txn(r, mom_acct, "2026-11-05", 5000, "Transfer", category="Transfer")
        mom_out = txn(r, mom_acct, "2026-11-06", -700, "Pharmacy", category="Health")

        with r.transaction():
            r.update("transactions", me_txn_id, {"inter_principal_link": mom_txn_id}, actor="t")
            r.update("transactions", mom_txn_id, {"inter_principal_link": me_txn_id}, actor="t")

        me_result = spending_by_category(r.conn, "me", "2026-11")
        mom_result = spending_by_category(r.conn, "mom", "2026-11")

        assert me_result == {}
        assert list(mom_result) == ["Health"]
        assert mom_result["Health"].sources == (f"transactions:{mom_out}",)

    def test_null_category_uncategorized(self):
        """Test 6: NULL category counts as 'uncategorized'."""
        r = world()
        _acct_id, _results = _make_spending_data(
            r,
            "me",
            "2026-11",
            [
                ("2026-11-05", -3000, None),
            ],
        )
        result = spending_by_category(r.conn, "me", "2026-11")
        assert UNCATEGORIZED in result
        assert result[UNCATEGORIZED].cents == 3000

    def test_no_rows_empty_dict(self):
        """Test 7: No rows: empty dict."""
        r = world()
        account(r, "me", "me_acct")
        result = spending_by_category(r.conn, "me", "2026-11")
        assert result == {}


class TestBudgetVsActual:
    """Tests 8 for budget_vs_actual."""

    def test_budget_with_spending(self):
        """Test 8a: budgeted with spending."""
        r = world()
        _acct_id, _results = _make_spending_data(
            r,
            "me",
            "2026-11",
            [
                ("2026-11-05", -3000, "Groceries"),
                ("2026-11-10", -2000, "Transport"),
            ],
        )
        budget = {"Groceries": 5000, "Transport": 1000, "Dining": 3000}
        result = budget_vs_actual(r.conn, "me", "2026-11", budget)

        assert [line.category for line in result] == ["Dining", "Groceries", "Transport"]

        groc = result[1]
        assert groc.category == "Groceries"
        assert groc.budget_cents == 5000
        assert groc.actual.cents == 3000
        assert groc.remaining_cents == 2000

        trans = result[2]
        assert trans.category == "Transport"
        assert trans.budget_cents == 1000
        assert trans.actual.cents == 2000
        assert trans.remaining_cents == -1000

        dining = result[0]
        assert dining.category == "Dining"
        assert dining.budget_cents == 3000
        assert dining.actual.cents == 0
        assert dining.actual.formula == "no payments out"
        assert dining.actual.sources == ()
        assert dining.remaining_cents == 3000

    def test_budgeted_with_none(self):
        """Test 8b: budgeted with none (zero figure, formula 'no payments out', no sources)."""
        r = world()
        account(r, "me", "me_acct")
        budget = {"Groceries": 5000}
        result = budget_vs_actual(r.conn, "me", "2026-11", budget)
        assert len(result) == 1
        assert result[0].category == "Groceries"
        assert result[0].budget_cents == 5000
        assert result[0].actual.cents == 0
        assert result[0].actual.formula == "no payments out"
        assert result[0].actual.sources == ()
        assert result[0].remaining_cents == 5000

    def test_spending_with_no_budget(self):
        """Test 8c: spending with no budget (budget_cents 0)."""
        r = world()
        _acct_id, _results = _make_spending_data(
            r,
            "me",
            "2026-11",
            [
                ("2026-11-05", -3000, "Groceries"),
            ],
        )
        budget = {}
        result = budget_vs_actual(r.conn, "me", "2026-11", budget)
        assert len(result) == 1
        assert result[0].category == "Groceries"
        assert result[0].budget_cents == 0
        assert result[0].actual.cents == 3000
        assert result[0].remaining_cents == -3000

    def test_sorted_by_category(self):
        """Test 8d: sorted by category."""
        r = world()
        _acct_id, _results = _make_spending_data(
            r,
            "me",
            "2026-11",
            [
                ("2026-11-05", -3000, "Zebra"),
                ("2026-11-10", -2000, "Alpha"),
            ],
        )
        budget = {"Beta": 1000}
        result = budget_vs_actual(r.conn, "me", "2026-11", budget)
        assert [line.category for line in result] == ["Alpha", "Beta", "Zebra"]

    def test_remaining_cents_negative(self):
        """Test 8e: remaining_cents exact (can be negative)."""
        r = world()
        _acct_id, _results = _make_spending_data(
            r,
            "me",
            "2026-11",
            [
                ("2026-11-05", -5000, "Groceries"),
            ],
        )
        budget = {"Groceries": 3000}
        result = budget_vs_actual(r.conn, "me", "2026-11", budget)
        assert result[0].remaining_cents == -2000


class TestFigureValidation:
    """Test 9: Figure itself validation."""

    def test_empty_formula_raises(self):
        """Empty formula raises FigureError."""
        with pytest.raises(FigureError):
            Figure(
                label="Test",
                principal="me",
                cents=100,
                formula="",
                sources=("transactions:1",),
            )

    def test_empty_principal_raises(self):
        """Empty principal raises FigureError."""
        with pytest.raises(FigureError):
            Figure(
                label="Test",
                principal="",
                cents=100,
                formula="test",
                sources=("transactions:1",),
            )

    def test_non_zero_no_sources_raises(self):
        """Non-zero with no sources raises FigureError."""
        with pytest.raises(FigureError):
            Figure(
                label="Test",
                principal="me",
                cents=100,
                formula="test",
                sources=(),
            )

    def test_zero_no_sources_ok(self):
        """Zero with no sources is fine."""
        f = Figure(label="Test", principal="me", cents=0, formula="test", sources=())
        assert f.cents == 0
        assert f.sources == ()

    def test_unsorted_sources_raises(self):
        """Unsorted sources raise FigureError."""
        with pytest.raises(FigureError):
            Figure(
                label="Test",
                principal="me",
                cents=100,
                formula="test",
                sources=("transactions:2", "transactions:1"),
            )


class TestHypothesis:
    """Test 10: Hypothesis-based random testing."""

    @given(
        st.lists(
            st.tuples(
                st.integers(min_value=1, max_value=28),
                st.integers(min_value=-100000, max_value=100000).filter(lambda x: x != 0),
                st.sampled_from(["Groceries", "Transport", "Dining"]),
            ),
            max_size=30,
        ),
    )
    @settings(max_examples=100)
    def test_spending_sum_matches(self, entries):
        """Hypothesis test for spending sum matching."""
        r = world()

        me_acct = account(r, "me", "me_acct")
        me_entries = [(d, c, cat) for d, c, cat in entries if c < 0]
        for date, cents, category in me_entries:
            txn(r, me_acct, f"2026-11-{date:02d}", cents, category=category)

        mom_acct = account(r, "mom", "mom_acct")
        mom_entries = [(d, c, cat) for d, c, cat in entries if c < 0]
        for date, cents, category in mom_entries:
            txn(r, mom_acct, f"2026-11-{date:02d}", cents, category=category)

        me_expected = sum(-c for _, c, _ in me_entries)
        mom_expected = sum(-c for _, c, _ in mom_entries)

        me_result = spending_by_category(r.conn, "me", "2026-11")
        mom_result = spending_by_category(r.conn, "mom", "2026-11")

        me_actual = sum(f.cents for f in me_result.values())
        mom_actual = sum(f.cents for f in mom_result.values())

        assert me_actual == me_expected
        assert mom_actual == mom_expected
