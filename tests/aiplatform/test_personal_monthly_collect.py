"""Tests for collect in monthly close (spec 20.9, 20.13)."""

import pytest

from aiplatform.personal.monthly import collect
from tests.aiplatform.restricted_world import account, balance, txn, world


@pytest.fixture()
def r():
    """A fresh restricted world."""
    return world()


class TestMissingStatements:
    """Test 1: missing_statements detection."""

    def test_missing_statements(self, r):
        """A covers half the month, B all of it, C nothing: A and C are named, not mom's D."""
        # Create accounts A, B, C, D for "me"
        acct_a = account(r, "me", "acct-a")
        acct_b = account(r, "me", "acct-b")
        acct_c = account(r, "me", "acct-c")
        account(r, "mom", "acct-d")

        # A has a transaction on 2026-11-05
        txn(r, acct_a, "2026-11-05", 1000)

        # B has a balance at both ends of the month
        balance(r, acct_b, "2026-10-31", 5000)
        balance(r, acct_b, "2026-11-30", 5000)

        # C has nothing
        # D (mom's) has nothing

        close = collect(r.conn, "me", "2026-11")

        assert [ms.account_id for ms in close.missing_statements] == [acct_a, acct_c]
        ms = close.missing_statements[1]
        assert ms.account_id == acct_c
        assert ms.institution == "Bank"
        assert ms.last4 is None
        assert ms.last_imported is None


class TestUncategorized:
    """Test 2: uncategorized count."""

    def test_uncategorized(self, r):
        """Two unsorted payments in Nov; sorted, October, linked and money in don't count: 2."""
        acct = account(r, "me", "acct-x")

        # Two NULL-category transactions in November
        txn(r, acct, "2026-11-01", -100, category=None)
        txn(r, acct, "2026-11-15", -200, category=None)
        txn(r, acct, "2026-11-16", 250, category=None)

        # One categorized transaction in November
        txn(r, acct, "2026-11-10", -300, category="Food")

        # One NULL-category on 2026-10-31 (outside November)
        txn(r, acct, "2026-10-31", -400, category=None)

        # A pair linked inter-principal: me -500 and mom +500, both NULL category
        acct_mom = account(r, "mom", "acct-mom")
        me_txn_id = txn(r, acct, "2026-11-20", -500, category=None)
        mom_txn_id = txn(r, acct_mom, "2026-11-20", 500, category=None)
        # Set inter_principal_link on both (must reference actual transaction ids)
        r.update(
            "transactions",
            me_txn_id,
            {"inter_principal_link": mom_txn_id},
            actor="owner",
        )
        r.update(
            "transactions",
            mom_txn_id,
            {"inter_principal_link": me_txn_id},
            actor="owner",
        )

        close = collect(r.conn, "me", "2026-11")
        assert close.uncategorized == 2


class TestBudgetLines:
    """Test 3: budget lines equal budget_vs_actual with stored budget."""

    def test_budget_lines(self, r):
        """Stored Food budget of 50000 matches budget_vs_actual output."""
        acct = account(r, "me", "acct-y")

        # Insert a Food budget of 50000
        r.insert(
            "budgets",
            {
                "principal": "me",
                "category": "Food",
                "cents": 50000,
                "start_month": "2026-01",
                "end_month": None,
            },
            actor="owner",
        )

        # Some Food transactions in November
        txn(r, acct, "2026-11-01", 10000, category="Food")
        txn(r, acct, "2026-11-10", 20000, category="Food")

        close = collect(r.conn, "me", "2026-11")

        # Compare with budget_vs_actual directly
        from aiplatform.personal.figures import budget_vs_actual

        expected = tuple(budget_vs_actual(r.conn, "me", "2026-11", {"Food": 50000}))
        assert len(close.budget) == len(expected)
        for actual_line, expected_line in zip(close.budget, expected, strict=False):
            assert actual_line.category == expected_line.category
            assert actual_line.budget_cents == expected_line.budget_cents
            assert actual_line.actual.cents == expected_line.actual.cents


class TestBudgetOverride:
    """Test 4: collect(..., budget=...) uses the override, not the stored budget."""

    def test_budget_override(self, r):
        """Override budget={'Fun': 100} replaces stored Food budget."""
        acct = account(r, "me", "acct-z")

        # Insert a Food budget of 50000
        r.insert(
            "budgets",
            {
                "principal": "me",
                "category": "Food",
                "cents": 50000,
                "start_month": "2026-01",
                "end_month": None,
            },
            actor="owner",
        )

        # Some Food transactions in November
        txn(r, acct, "2026-11-01", 10000, category="Food")

        # Override with {"Fun": 100}
        close = collect(r.conn, "me", "2026-11", budget={"Fun": 100})

        # Should use the override, not the stored Food budget
        assert len(close.budget) == 1
        assert close.budget[0].category == "Fun"
        assert close.budget[0].budget_cents == 100
