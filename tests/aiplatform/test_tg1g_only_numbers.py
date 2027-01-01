"""The calculator adds numbers only, and a long whole number is exact or refused."""

import pytest

from aiplatform.pipeline_engine.calc import CANT, TOO_BIG, CalcError, work_out

DAY = 'add_days("2026-01-01", 1)'


@pytest.mark.parametrize(
    "line",
    [
        '"a" + "b"',
        f"{DAY} - {DAY}",
        'weekday("2026-12-31") + weekday("2026-12-31")',
        '"a" * days("2026-01-01", "2026-01-04")',
        f"{DAY} + 1",
        f"1 + {DAY}",
    ],
)
def test_text_and_dates_have_no_sums(line: str) -> None:
    """Python would join the texts and give a time span for the dates."""
    with pytest.raises(CalcError) as refused:
        work_out(line)
    assert str(refused.value) == CANT


def test_the_longest_whole_number_is_exact() -> None:
    """28 digits are what the sums keep."""
    longest = "9" * 28
    assert work_out(longest) == longest
    assert work_out(f"{longest} - 1") == "9" * 27 + "8"


@pytest.mark.parametrize("line", ["9" * 29, "9" * 30, "9" * 28 + " + 1", "10**28"])
def test_a_longer_number_is_refused_not_rounded(line: str) -> None:
    """It came back rounded, and looked exact."""
    with pytest.raises(CalcError) as refused:
        work_out(line)
    assert str(refused.value) == TOO_BIG


def test_the_smallest_fraction() -> None:
    """A tiny number is kept down to 30 places."""
    assert work_out("0.1**30") == "0." + "0" * 29 + "1"
    with pytest.raises(CalcError):
        work_out("0.1**31")
