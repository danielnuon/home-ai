"""Floor and rest are exact or refused, and an error never carries the line."""

from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.pipeline_engine.calc import CANT, TOO_BIG, CalcError, work_out

WHOLE = st.integers(-(10**28) + 1, 10**28 - 1)
STEP = st.sampled_from(["0.007", "-0.007", "3", "-7", "0.1", "9999999999999999999999999999"])


@given(WHOLE, STEP)
def test_floor_and_rest_are_exact_or_refused(number: int, step: str) -> None:
    """A rounded quotient gave a rest that was too big, or below zero."""
    for sign in ("//", "%"):
        try:
            got = Fraction(work_out(f"{number} {sign} {step}"))
        except CalcError as refused:
            assert str(refused) == TOO_BIG
            continue
        by = Fraction(step)
        assert got == (number // by if sign == "//" else number % by)


@pytest.mark.parametrize(
    ("line", "answer"),
    [
        ("-7 // 2", "-4"),
        ("7 // -2", "-4"),
        ("-7 % 2", "1"),
        ("7 % -2", "-1"),
        ("-8 % 2", "0"),
        ("7 // 0.1", "70"),
        ("8489566763742974817050351731 % 7", str(8489566763742974817050351731 % 7)),
        ("round(1.23456789012, 10)", "1.2345678901"),
        ("(0.1 / 7) * (0.1 / 7) * 0", "0"),
    ],
)
def test_answers(line: str, answer: str) -> None:
    """The signs follow Python, and nothing times nothing is nothing."""
    assert work_out(line) == answer


@pytest.mark.parametrize("line", ["round(1234.5, -2)", "round(1.5, 11)"])
def test_round_takes_0_to_10_places(line: str) -> None:
    """Minus two places gave 1235, which is wrong without a word."""
    with pytest.raises(CalcError) as refused:
        work_out(line)
    assert str(refused.value) == CANT


@pytest.mark.parametrize("line", ["1 +", "1 / 0", "zebra", 'weekday("zebra")', "5 % 0", "5 // 0"])
def test_an_error_does_not_carry_the_line(line: str) -> None:
    """A log that prints the chain would print what the Owner asked."""
    with pytest.raises(CalcError) as refused:
        work_out(line)
    assert refused.value.__cause__ is None
    assert refused.value.__context__ is None or refused.value.__suppress_context__
