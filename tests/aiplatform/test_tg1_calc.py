"""Tests for the calculator module."""

from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.pipeline_engine.calc import CalcError, work_out

# --- Basic arithmetic tests ---


def test_add_fractions():
    """0.1 + 0.2 = 0.3."""
    assert work_out("0.1 + 0.2") == "0.3"


def test_multiply():
    """0.18 * 64.50 = 11.61."""
    assert work_out("0.18 * 64.50") == "11.61"


def test_round_half_up():
    """round(2.675, 2) = 2.68 (half up)."""
    assert work_out("round(2.675, 2)") == "2.68"


def test_floor_div():
    """-7 // 2 with Decimal gives -4."""
    assert work_out("-7 // 2") == "-4"


def test_mod():
    """-7 % 2 with Decimal gives 1."""
    assert work_out("-7 % 2") == "1"


# --- Rejected expressions ---


@pytest.mark.parametrize(
    "line",
    [
        "1/0",
        "9**9**9",
        "10**31",
        "sqrt(-1)",
        '"a" * 9',
        "True + 1",
        "1e999",
        "100 open brackets",
        '__import__("os")',
        "(1).real",
        "[1][0]",
        "x",
        "round(1, n=2)",
        'f"{1}"',
        "",
    ],
)
def test_rejected(line):
    """These expressions should be refused."""
    if line == "100 open brackets":
        line = "(" * 100
    with pytest.raises(CalcError):
        work_out(line)


# --- Date tests ---


@given(
    st.dates(min_value=date(1, 1, 1), max_value=date(9999, 12, 31)),
    st.dates(min_value=date(1, 1, 1), max_value=date(9999, 12, 31)),
)
@settings(max_examples=50)
def test_days(a: date, b: date):
    """days(a, b) equals (b - a).days."""
    result = work_out(f'days("{a}", "{b}")')
    expected = (b - a).days
    assert result == str(expected)


@given(
    st.dates(min_value=date(1, 1, 1), max_value=date(9999, 12, 31)),
    st.dates(min_value=date(1, 1, 1), max_value=date(9999, 12, 31)),
)
@settings(max_examples=50)
def test_add_days(a: date, b: date):
    """add_days(a, days(a, b)) == b."""
    d = (b - a).days
    result = work_out(f'add_days("{a}", {d})')
    assert result == b.isoformat()


# --- Integer arithmetic tests ---


@given(
    st.integers(min_value=-(10**6), max_value=10**6),
    st.integers(min_value=-(10**6), max_value=10**6),
)
@settings(max_examples=50)
def test_add(a: int, b: int):
    """a + b equals Python's own."""
    assert work_out(f"{a} + {b}") == str(a + b)


@given(
    st.integers(min_value=-(10**6), max_value=10**6),
    st.integers(min_value=-(10**6), max_value=10**6),
)
@settings(max_examples=50)
def test_sub(a: int, b: int):
    """a - b equals Python's own."""
    assert work_out(f"{a} - {b}") == str(a - b)


@given(
    st.integers(min_value=-(10**6), max_value=10**6),
    st.integers(min_value=-(10**6), max_value=10**6),
)
@settings(max_examples=50)
def test_mul(a: int, b: int):
    """a * b equals Python's own."""
    assert work_out(f"{a} * {b}") == str(a * b)


# --- Random text tests ---


@given(st.text(max_size=80))
@settings(max_examples=100)
def test_random_text(line: str):
    """Only a string or CalcError, and the error never holds a line of 6+ chars."""
    try:
        result = work_out(line)
        assert isinstance(result, str)
    except CalcError as e:
        msg = str(e)
        from aiplatform.pipeline_engine.calc import BAD_DATE, CANT, TOO_BIG

        assert msg in (CANT, TOO_BIG, BAD_DATE), f"Unexpected error message: {msg}"
