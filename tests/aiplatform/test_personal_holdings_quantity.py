"""Tests for parse_quantity in finance_holdings."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.personal.finance_holdings import parse_quantity
from aiplatform.personal.finance_import import StatementError


class TestParseQuantityBasic:
    """Basic valid inputs."""

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("12", 12000000),
            ("0.5", 500000),
            (" 1,234.000001 ", 1234000001),
            ("0", 0),
            ("007", 7000000),
        ],
    )
    def test_valid(self, text: str, expected: int) -> None:
        """Test valid quantity strings."""
        assert parse_quantity(text) == expected


class TestParseQuantityRefused:
    """Inputs that must raise StatementError."""

    @pytest.mark.parametrize(
        "text",
        [
            "",
            " ",
            "-1",
            "1.0000001",
            "1e3",
            "nan",
            "inf",
            "1.2.3",
            "abc",
            ".",
            "1.",
        ],
    )
    def test_refused(self, text: str) -> None:
        """Test that invalid quantities raise StatementError."""
        with pytest.raises(StatementError):
            parse_quantity(text)


class TestParseQuantityHypothesis:
    """Hypothesis property: result is int >= 0 or raises StatementError."""

    @given(st.text())
    def test_property(self, text: str) -> None:
        """Property: parse_quantity returns int >= 0 or raises StatementError."""
        try:
            result = parse_quantity(text)
            assert isinstance(result, int)
            assert result >= 0
        except StatementError:
            pass
