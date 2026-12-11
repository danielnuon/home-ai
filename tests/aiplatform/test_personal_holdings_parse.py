"""Tests for parse_holdings_csv (hd1b1)."""

from aiplatform.personal.finance_holdings import HoldingColumns, ParsedHolding, parse_holdings_csv


class TestParseHoldingsCsv:
    """Happy-path tests for parse_holdings_csv."""

    def test_three_row_file(self):
        """A 3-row file in order with source_row 2, 3, 4; ticker uppercased; cost basis parsed."""
        csv_text = 'Symbol,Quantity,Cost Basis\n brk.b ,10,"$1,234.56"\nAAPL,5,$2000.00\nMSFT,3,\n'
        result = parse_holdings_csv(csv_text, HoldingColumns())
        assert len(result) == 3

        # Row 2: BRK.B, 10 shares, $1,234.56 = 123456 cents
        assert result[0] == ParsedHolding(
            ticker="BRK.B",
            quantity_micro=10_000_000,
            cost_basis_cents=123456,
            source_row=2,
        )

        # Row 3: AAPL, 5 shares, $2000.00 = 200000 cents
        assert result[1] == ParsedHolding(
            ticker="AAPL",
            quantity_micro=5_000_000,
            cost_basis_cents=200000,
            source_row=3,
        )

        # Row 4: MSFT, 3 shares, empty cost basis = None
        assert result[2] == ParsedHolding(
            ticker="MSFT",
            quantity_micro=3_000_000,
            cost_basis_cents=None,
            source_row=4,
        )

    def test_no_cost_basis_column(self):
        """HoldingColumns(cost_basis=None): a file without that column.

        Every cost basis is None.
        """
        csv_text = "Symbol,Quantity\nAAPL,10\nMSFT,5\n"
        columns = HoldingColumns(cost_basis=None)
        result = parse_holdings_csv(csv_text, columns=columns)
        assert len(result) == 2
        assert result[0] == ParsedHolding(
            ticker="AAPL",
            quantity_micro=10_000_000,
            cost_basis_cents=None,
            source_row=2,
        )
        assert result[1] == ParsedHolding(
            ticker="MSFT",
            quantity_micro=5_000_000,
            cost_basis_cents=None,
            source_row=3,
        )

    def test_blank_row_skipped(self):
        """A blank row (all cells empty) is skipped and later rows keep their real line numbers."""
        csv_text = "Symbol,Quantity,Cost Basis\nAAPL,10,$100.00\n\nMSFT,5,$200.00\n"
        result = parse_holdings_csv(csv_text, HoldingColumns())
        assert len(result) == 2
        # First row is line 2
        assert result[0].source_row == 2
        # Blank row (line 3) is skipped, MSFT is line 4
        assert result[1].source_row == 4

    def test_header_only(self):
        """Header-only file: ()."""
        csv_text = "Symbol,Quantity,Cost Basis\n"
        result = parse_holdings_csv(csv_text, HoldingColumns())
        assert result == ()
