"""Tests for render in monthly close (spec 20.9, 20.13; decision 233)."""

from aiplatform.personal.figures import BudgetLine, Figure
from aiplatform.personal.monthly import MissingStatement, MonthlyClose, render
from aiplatform.personal.rent import RentStatement


def fig(cents: int, n: int = 1) -> Figure:
    """Build a Figure for testing."""
    sources = tuple(f"transactions:t{i}" for i in range(n)) if cents else ()
    return Figure(label="x", principal="me", cents=cents, formula="f", sources=sources)


def _close(**kwargs) -> MonthlyClose:
    """Build a MonthlyClose with defaults."""
    return MonthlyClose(
        principal="me",
        month="2026-11",
        missing_statements=kwargs.get("missing_statements", ()),
        uncategorized=kwargs.get("uncategorized", 0),
        budget=kwargs.get("budget", ()),
        net_worth=kwargs.get("net_worth", fig(0)),
        rent=kwargs.get("rent", ()),
    )


class TestFullClose:
    """Test 1: full close heading and section order."""

    def test_full_close(self):
        """Heading and section order."""
        close = _close()
        text = render(close, "Mom")
        lines = text.splitlines()
        assert lines[0] == "# Monthly close, 2026-11, Mom"
        headings = [line for line in lines if line.startswith("## ")]
        assert headings == [
            "## Statements",
            "## Categorize",
            "## Budget",
            "## Net worth",
            "## Rent",
        ]


class TestMissingStatement:
    """Test 2: missing statement lines."""

    def test_with_last4(self):
        """- Bank ••1234: no full month yet (last import 2026-10-02)."""
        ms = MissingStatement(
            account_id="acct-1",
            institution="Bank",
            last4="1234",
            last_imported="2026-10-02",
        )
        close = _close(missing_statements=(ms,))
        text = render(close, "Me")
        lines = text.splitlines()
        stmt_lines = [line for line in lines if line.startswith("- Bank")]
        assert stmt_lines == ["- Bank ••1234: no full month yet (last import 2026-10-02)"]

    def test_without_last4(self):
        """- Bank: no full month yet (last import never) (no bullets glyphs)."""
        ms = MissingStatement(
            account_id="acct-1",
            institution="Bank",
            last4=None,
            last_imported=None,
        )
        close = _close(missing_statements=(ms,))
        text = render(close, "Me")
        lines = text.splitlines()
        stmt_lines = [line for line in lines if line.startswith("- Bank")]
        assert stmt_lines == ["- Bank: no full month yet (last import never)"]


class TestAllStatementsIn:
    """Test 3: no missing statements."""

    def test_all_statements_in(self):
        """The line 'All statements are in.'."""
        close = _close(missing_statements=())
        text = render(close, "Me")
        lines = text.splitlines()
        stmt_lines = [line for line in lines if line.startswith("All statements")]
        assert stmt_lines == ["All statements are in."]


class TestCategorize:
    """Test 4: uncategorized messages."""

    def test_three_uncategorized(self):
        """3 -> '3 transactions need a category.'."""
        close = _close(uncategorized=3)
        text = render(close, "Me")
        lines = text.splitlines()
        cat_lines = [
            line for line in lines if "transaction" in line.lower() or "categor" in line.lower()
        ]
        assert "3 transactions need a category." in cat_lines

    def test_one_uncategorized(self):
        """1 -> '1 transaction needs a category.'."""
        close = _close(uncategorized=1)
        text = render(close, "Me")
        lines = text.splitlines()
        cat_lines = [
            line for line in lines if "transaction" in line.lower() or "categor" in line.lower()
        ]
        assert "1 transaction needs a category." in cat_lines

    def test_zero_uncategorized(self):
        """0 -> 'Everything is categorized.'."""
        close = _close(uncategorized=0)
        text = render(close, "Me")
        lines = text.splitlines()
        cat_lines = [line for line in lines if "categor" in line.lower()]
        assert "Everything is categorized." in cat_lines


class TestBudgetTable:
    """Test 5: budget table."""

    def test_budget_table(self):
        """Header, separator, a row with amounts, and no lines case."""
        actual = fig(51234, 2)
        bl = BudgetLine(
            category="Food",
            budget_cents=50000,
            actual=actual,
            remaining_cents=-1234,
        )
        close = _close(budget=(bl,))
        text = render(close, "Me")
        lines = text.splitlines()
        assert "| Category | Budget | Actual | Left |" in lines
        assert "| --- | --- | --- | --- |" in lines
        assert "| Food | $500.00 | $512.34 | -$12.34 |" in lines

    def test_no_budget(self):
        """No lines -> 'No budget set.'."""
        close = _close(budget=())
        text = render(close, "Me")
        lines = text.splitlines()
        budget_lines = [
            line for line in lines if "budget" in line.lower() or line == "No budget set."
        ]
        assert "No budget set." in budget_lines


class TestNetWorth:
    """Test 6: net worth line."""

    def test_multiple_accounts(self):
        """'$1,234.56 on 2026-11-30, from 2 accounts.'."""
        nw = fig(123456, 2)
        close = _close(net_worth=nw)
        text = render(close, "Me")
        lines = text.splitlines()
        nw_lines = [
            line for line in lines if "Net worth" not in line and "$" in line and "from" in line
        ]
        assert "$1,234.56 on 2026-11-30, from 2 accounts." in nw_lines

    def test_one_account(self):
        """One source -> 'from 1 account.'."""
        nw = fig(123456, 1)
        close = _close(net_worth=nw)
        text = render(close, "Me")
        lines = text.splitlines()
        nw_lines = [
            line for line in lines if "Net worth" not in line and "$" in line and "from" in line
        ]
        assert "$1,234.56 on 2026-11-30, from 1 account." in nw_lines


class TestRent:
    """Test 7: rent lines."""

    def test_with_lease(self):
        """'- Lease L1: charged $3,000.00, paid $1,500.00, balance $1,500.00'."""
        charged = fig(300000, 1)
        paid = fig(150000, 1)
        balance = fig(150000, 1)
        rs = RentStatement(
            lease_id="L1", through="2026-11", charged=charged, paid=paid, balance=balance
        )
        close = _close(rent=(rs,))
        text = render(close, "Me")
        lines = text.splitlines()
        rent_lines = [line for line in lines if line.startswith("- Lease")]
        assert "- Lease L1: charged $3,000.00, paid $1,500.00, balance $1,500.00" in rent_lines

    def test_no_leases(self):
        """None -> 'No leases.'."""
        close = _close(rent=())
        text = render(close, "Me")
        lines = text.splitlines()
        rent_lines = [line for line in lines if "lease" in line.lower()]
        assert "No leases." in rent_lines


class TestTrailingNewline:
    """Test 8: output ends with exactly one newline."""

    def test_trailing_newline(self):
        """Output ends with exactly one newline."""
        close = _close()
        text = render(close, "Me")
        assert text.endswith("\n")
        assert not text.endswith("\n\n")


class TestPipeInCategory:
    """Test 9: a category named '| x |' is shown with its pipes escaped."""

    def test_pipe_in_category(self):
        r"""Pipes in category names are escaped."""
        actual = fig(1000, 1)
        bl = BudgetLine(
            category="| x |",
            budget_cents=50000,
            actual=actual,
            remaining_cents=49000,
        )
        close = _close(budget=(bl,))
        text = render(close, "Me")
        lines = text.splitlines()
        # The category should have escaped pipes
        assert r"\| x \|" in text
        # The table row should have escaped pipes
        assert "| \\| x \\| | $500.00 | $10.00 | $490.00 |" in lines


def test_a_category_with_line_breaks_stays_one_row():
    """A newline in a category name can't split the budget table (spec 8.9.6, T3)."""
    line = BudgetLine(category="Food\n| x", budget_cents=100, actual=fig(0), remaining_cents=100)
    lines = render(_close(budget=(line,)), "Me").splitlines()
    assert "| Food \\| x | $1.00 | $0.00 | $1.00 |" in lines
