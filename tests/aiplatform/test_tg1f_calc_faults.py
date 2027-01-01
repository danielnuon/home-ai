"""Tests for calculator fault handling and edge cases."""

import pytest

from aiplatform.pipeline_engine.calc import (
    BAD_DATE,
    CANT,
    TOO_BIG,
    CalcError,
    work_out,
)

# --- Power tests ---


def test_pow_2_3():
    """2**3 is 8."""
    assert work_out("2**3") == "8"


def test_pow_2_neg2():
    """2**-2 is 0.25."""
    assert work_out("2**-2") == "0.25"


def test_pow_1_05_10():
    """1.05**10 * 100 is 162.889462677744140625."""
    assert work_out("1.05**10 * 100") == "162.889462677744140625"


@pytest.mark.parametrize("line", ["2**0.5", "2**65", "9**9**9"])
def test_pow_refused(line):
    """2**0.5, 2**65, 9**9**9 are refused."""
    with pytest.raises(CalcError):
        work_out(line)


# --- Refused expressions ---


@pytest.mark.parametrize(
    "line",
    [
        "round(1, 1e9999999)",
        'add_days("2026-12-31", 1e9999999)',
        'add_days("2026-12-31", 1.7)',
        "round(1.234, 1.5)",
        '"abc"',
    ],
)
def test_refused(line):
    """These expressions should be refused."""
    with pytest.raises(CalcError):
        work_out(line)


def test_date_minus_date():
    """A date minus a date is refused."""
    with pytest.raises(CalcError):
        work_out('"2026-12-31" - "2027-04-15"')


def test_days_pow9():
    """days("0001-01-01", "9999-12-31")**9 is refused."""
    with pytest.raises(CalcError):
        work_out('days("0001-01-01", "9999-12-31")**9')


# --- Valid arithmetic with days ---


def test_days_div7():
    """days("2026-12-31", "2027-04-15") / 7 is 15."""
    assert work_out('days("2026-12-31", "2027-04-15") / 7') == "15"


def test_round_days_div7_1():
    """round(days("2026-12-31", "2027-04-16") / 7, 1) is 15.1."""
    assert work_out('round(days("2026-12-31", "2027-04-16") / 7, 1)') == "15.1"


def test_abs_days():
    """abs(days("2027-04-15", "2026-12-31")) is 105."""
    assert work_out('abs(days("2027-04-15", "2026-12-31"))') == "105"


# --- add_days edge cases ---


def test_add_days_small_year():
    """add_days("0099-12-31", 1) is 0100-01-01."""
    assert work_out('add_days("0099-12-31", 1)') == "0100-01-01"


# --- Error constants ---


def test_cant_error():
    """CANT error is raised for unworkable lines."""
    with pytest.raises(CalcError) as exc_info:
        work_out('"abc"')
    assert str(exc_info.value) == CANT


def test_too_big_error():
    """TOO_BIG error is raised for numbers that are too large."""
    with pytest.raises(CalcError) as exc_info:
        work_out("round(1, 1e9999999)")
    assert str(exc_info.value) == TOO_BIG


def test_bad_date_error():
    """BAD_DATE error is raised when fromisoformat fails."""
    with pytest.raises(CalcError) as exc_info:
        work_out('add_days("not-a-date", 1)')
    assert str(exc_info.value) == BAD_DATE
