"""Tests for monthly budgets and month_end."""

import pytest

from aiplatform.personal.monthly import budgets_for, month_end
from tests.aiplatform.restricted_world import world


@pytest.fixture
def r():
    """Fresh restricted world with principals me, mom, dad."""
    return world()


def _insert_budget(r, principal, category, cents, start_month, end_month):  # noqa: PLR0913,PLR0917
    """Helper to insert a budget row."""
    r.insert(
        "budgets",
        {
            "principal": principal,
            "category": category,
            "cents": cents,
            "start_month": start_month,
            "end_month": end_month,
        },
        actor="owner",
    )


class TestBudgetsFor:
    """Tests for budgets_for function."""

    def test_food_2026_05(self, r):
        """Food 50000 from 2026-01 and Food 60000 from 2026-06: 2026-05 gives Food:50000."""
        _insert_budget(r, "me", "Food", 50000, "2026-01", None)
        _insert_budget(r, "me", "Food", 60000, "2026-06", None)
        result = budgets_for(r.conn, "me", "2026-05")
        assert result == {"Food": 50000}

    def test_food_2026_06(self, r):
        """2026-06 gives Food:60000."""
        _insert_budget(r, "me", "Food", 50000, "2026-01", None)
        _insert_budget(r, "me", "Food", 60000, "2026-06", None)
        result = budgets_for(r.conn, "me", "2026-06")
        assert result == {"Food": 60000}

    def test_food_2026_12(self, r):
        """2026-12 gives Food:60000."""
        _insert_budget(r, "me", "Food", 50000, "2026-01", None)
        _insert_budget(r, "me", "Food", 60000, "2026-06", None)
        result = budgets_for(r.conn, "me", "2026-12")
        assert result == {"Food": 60000}

    def test_food_2025_12(self, r):
        """2025-12 gives {} (before any budget)."""
        _insert_budget(r, "me", "Food", 50000, "2026-01", None)
        _insert_budget(r, "me", "Food", 60000, "2026-06", None)
        result = budgets_for(r.conn, "me", "2025-12")
        assert result == {}

    def test_fun_end_month_2026_03(self, r):
        """Fun 1000 from 2026-01 with end_month 2026-03: present for 2026-03."""
        _insert_budget(r, "me", "Fun", 1000, "2026-01", "2026-03")
        result = budgets_for(r.conn, "me", "2026-03")
        assert result == {"Fun": 1000}

    def test_fun_end_month_2026_04(self, r):
        """Fun 1000 from 2026-01 with end_month 2026-03: absent for 2026-04."""
        _insert_budget(r, "me", "Fun", 1000, "2026-01", "2026-03")
        result = budgets_for(r.conn, "me", "2026-04")
        assert result == {}

    def test_two_categories(self, r):
        """Two categories at once come back together."""
        _insert_budget(r, "me", "Food", 50000, "2026-01", None)
        _insert_budget(r, "me", "Fun", 1000, "2026-01", None)
        result = budgets_for(r.conn, "me", "2026-05")
        assert result == {"Food": 50000, "Fun": 1000}

    def test_mom_budgets_not_in_me(self, r):
        """Mom's rows never appear in me's result."""
        _insert_budget(r, "me", "Food", 50000, "2026-01", None)
        _insert_budget(r, "mom", "Food", 99999, "2026-01", None)
        result = budgets_for(r.conn, "me", "2026-05")
        assert result == {"Food": 50000}


class TestMonthEnd:
    """Tests for month_end function."""

    def test_feb_2026(self):
        """2026-02 is 2026-02-28."""
        assert month_end("2026-02") == "2026-02-28"

    def test_feb_2028(self):
        """2028-02 is 2028-02-29 (leap year)."""
        assert month_end("2028-02") == "2028-02-29"

    def test_dec_2026(self):
        """2026-12 is 2026-12-31."""
        assert month_end("2026-12") == "2026-12-31"

    def test_apr_2026(self):
        """2026-04 is 2026-04-30."""
        assert month_end("2026-04") == "2026-04-30"
