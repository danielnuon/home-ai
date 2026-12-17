"""Tests for parse_holdings_csv refusal paths (hd1b2r)."""

import csv
import io

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.finance_holdings import (
    MAX_ROWS,
    HoldingColumns,
    parse_holdings_csv,
)
from aiplatform.personal.finance_import import StatementError


class TestParseHoldingsCsvRefusals:
    """Refusal tests for parse_holdings_csv."""

    def test_missing_symbol_header(self):
        """CSV without a Symbol header is refused."""
        csv_text = "Quantity,Cost Basis\n10,$100.00\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns())
        assert "line 1" in str(exc_info.value)
        assert "Symbol" in str(exc_info.value)

    def test_missing_quantity_header(self):
        """CSV without a Quantity header is refused."""
        csv_text = "Symbol,Cost Basis\nAAPL,$100.00\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns())
        assert "line 1" in str(exc_info.value)
        assert "Quantity" in str(exc_info.value)

    def test_extra_cell_in_row(self):
        """A row with more cells than the header is refused."""
        csv_text = "Symbol,Quantity,Cost Basis\nAAPL,10,$100,extra\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns())
        assert "line 2" in str(exc_info.value)

    def test_missing_cell_in_row(self):
        """A row with fewer cells than the header is refused."""
        csv_text = "Symbol,Quantity,Cost Basis\nAAPL,10\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns())
        assert "line 2" in str(exc_info.value)

    def test_bad_ticker(self):
        """Ticker with spaces is refused."""
        csv_text = "Symbol,Quantity\nBAD TICKER,10\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns(cost_basis=None))
        assert "line 2" in str(exc_info.value)

    def test_empty_ticker(self):
        """Empty ticker string is refused."""
        csv_text = "Symbol,Quantity\n,10\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns(cost_basis=None))
        assert "line 2" in str(exc_info.value)

    def test_ticker_too_long(self):
        """Ticker of 13 characters is refused (max is 12)."""
        csv_text = "Symbol,Quantity\nABCDEFGHIJKLM,10\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns(cost_basis=None))
        assert "line 2" in str(exc_info.value)

    def test_negative_cost_basis(self):
        """Negative cost basis is refused."""
        csv_text = "Symbol,Quantity,Cost Basis\nAAPL,10,-$100.00\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns())
        assert "line 2" in str(exc_info.value)
        assert "negative cost basis" in str(exc_info.value)

    def test_duplicate_ticker(self):
        """A ticker that appears twice is refused, naming the second line."""
        csv_text = "Symbol,Quantity\nAAPL,10\nAAPL,5\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns(cost_basis=None))
        assert "line 3" in str(exc_info.value)
        assert "AAPL" in str(exc_info.value)

    def test_max_rows_exceeded(self):
        """More than MAX_ROWS positions is refused."""
        lines = ["Symbol,Quantity"]
        for i in range(MAX_ROWS + 1):
            lines.append(f"AAPL{i:04d},10")
        csv_text = "\n".join(lines) + "\n"
        with pytest.raises(StatementError) as exc_info:
            parse_holdings_csv(csv_text, HoldingColumns(cost_basis=None))
        assert "line" in str(exc_info.value)
        assert "more than" in str(exc_info.value)

    @given(st.text())
    @settings(max_examples=300)
    def test_any_text_returns_or_raises_statement_error(self, text):
        """parse_holdings_csv either returns or raises StatementError for any text.

        Nothing else.
        """
        try:
            result = parse_holdings_csv(text, HoldingColumns())
            assert isinstance(result, tuple)
        except StatementError:
            pass
        except ValueError as exc:
            pytest.fail(f"Unexpected ValueError: {exc}")


_CELL = st.text(alphabet='AZ09.-$," -x\n', max_size=8)


@given(st.lists(st.lists(_CELL, min_size=0, max_size=4), max_size=6))
@settings(max_examples=300)
def test_rows_under_a_valid_header_parse_or_refuse(rows: list[list[str]]):
    """Hostile rows under a real header give positions or StatementError, nothing else."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Symbol", "Quantity", "Cost Basis"])
    writer.writerows(rows)
    try:
        result = parse_holdings_csv(buf.getvalue(), HoldingColumns())
    except StatementError:
        return
    tickers = [h.ticker for h in result]
    assert len(tickers) == len(set(tickers))
