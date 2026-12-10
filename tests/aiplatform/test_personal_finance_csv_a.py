"""Tests for parse_amount in finance_csv (task p1a-csv-amount)."""

import hypothesis.strategies as st
import pytest
from hypothesis import given

from aiplatform.personal.finance_csv import parse_amount
from aiplatform.personal.finance_import import StatementError


# Test 1: parse_amount table (parametrize)
@pytest.mark.parametrize(
    "text,expected",
    [
        ("12", 1200),
        ("12.5", 1250),
        ("12.50", 1250),
        ("-12.50", -1250),
        ("+3.00", 300),
        ("$1,234.56", 123456),
        ("-$1,234.5", -123450),
        ("(12.00)", -1200),
        ("($7.05)", -705),
        (" 0.01 ", 1),
        ("0", 0),
        ("1,000,000.00", 100000000),
        ("-0.00", 0),
    ],
)
def test_parse_amount_table(text: str, expected: int) -> None:
    """Test parse_amount with a table of valid inputs."""
    assert parse_amount(text) == expected


# Test 2: parse_amount raises StatementError (parametrize)
@pytest.mark.parametrize(
    "bad",
    [
        "",
        "  ",
        "12.345",
        "abc",
        "-(5.00)",
        "1.2.3",
        "$",
        "12-",
    ],
)
def test_parse_amount_raises(bad: str) -> None:
    """Test parse_amount raises StatementError for invalid inputs."""
    with pytest.raises(StatementError):
        parse_amount(bad)


# Test 3: Hypothesis round-trip
@given(st.integers(-(10**9), 10**9))
def test_parse_amount_hypothesis(cents: int) -> None:
    """Hypothesis: formatting as plain decimal and parsing returns c."""
    formatted = f"{'-' if cents < 0 else ''}{abs(cents) // 100}.{abs(cents) % 100:02d}"
    assert parse_amount(formatted) == cents


@given(st.integers(-(10**9), 10**9))
def test_parse_amount_hypothesis_commas(cents: int) -> None:
    """Hypothesis: formatting with thousands commas and parsing returns c."""
    int_part = f"{abs(cents) // 100:,}"
    formatted = f"{'-' if cents < 0 else ''}{int_part}.{abs(cents) % 100:02d}"
    assert parse_amount(formatted) == cents
