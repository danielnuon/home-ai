---
id: tg1h-big-division
kind: feature
risk: R2
priority: 2
steps: 20
minutes: 25
data_class: public
depends_on: [tg1g-only-numbers]
allowed_paths:
  - src/aiplatform/pipeline_engine/calc.py
  - tests/aiplatform/test_tg1h_big_division.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg1h_big_division.py tests/aiplatform/test_tg1g_only_numbers.py tests/aiplatform/test_tg1_calc.py tests/aiplatform/test_tg1f_calc_faults.py
  - ruff check src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1h_big_division.py
  - ruff format --check src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1h_big_division.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1h_big_division.py
  - pydoclint src/aiplatform/pipeline_engine/calc.py
---
# The calculator: floor and rest of big numbers

## Goal
`//` and `%` divide first and round at 28 digits, so `10342903056898228954943359 % 0.007` answers 0 instead of 0.006, and others answer a rest below zero. `round(1234.5, -2)` answers 1235. A chained error shows the line in a log.

Everything is finished. Do the two steps exactly, run the checks, and stop.

## Step 1
Run this script once:

```python
from pathlib import Path

path = Path("src/aiplatform/pipeline_engine/calc.py")
text = path.read_text()
pairs = [
    (
        """    result = a / b
    truncated = result.to_integral_value(rounding=decimal.ROUND_FLOOR)
    return truncated
""",
        """    return _floor_and_rest(a, b)[0]
""",
    ),
    (
        """    return a - _python_floor_div(a, b) * b
""",
        """    return _floor_and_rest(a, b)[1]
""",
    ),
    (
        """def _python_floor_div(""",
        '''def _floor_and_rest(a: Decimal, b: Decimal) -> tuple[Decimal, Decimal]:
    """Floor and rest as Python gives them, exact; refused when 28 digits can't hold them."""
    with localcontext() as exact:
        exact.traps[decimal.Inexact] = True
        try:
            quotient, rest = a // b, a % b
            if rest and (rest < 0) != (b < 0):
                quotient, rest = quotient - 1, rest + b
        except (decimal.Inexact, decimal.InvalidOperation):
            raise CalcError(TOO_BIG) from None
    return quotient, rest


def _python_floor_div(''',
    ),
    (
        """        n = _whole(args[1])
    return x""",
        """        n = _whole(args[1])
    if not 0 <= n <= 10:
        raise CalcError(CANT)
    return x""",
    ),
    (
        """            raise CalcError(TOO_BIG)
        try:
            adjusted""",
        """            raise CalcError(TOO_BIG)
        if not val:
            return Decimal(0)
        try:
            adjusted""",
    ),
    (
        """RecursionError, MemoryError) as e:
        raise CalcError(CANT) from e""",
        """RecursionError, MemoryError):
        raise CalcError(CANT) from None  # a chained error would show the line in a log""",
    ),
    (
        """MemoryError, OverflowError) as e:
            raise CalcError(CANT) from e""",
        """MemoryError, OverflowError):
            raise CalcError(CANT) from None""",
    ),
    (
        """(ValueError, AttributeError) as e:
        raise CalcError(BAD_DATE) from e""",
        """(ValueError, AttributeError):
        raise CalcError(BAD_DATE) from None""",
    ),
]
for old, new in pairs:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
```

## Step 2
Create `tests/aiplatform/test_tg1h_big_division.py` with exactly this text:

```python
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
```

## Boundaries
Only the listed paths. Change nothing else in them.

## Done when
All checks pass.

Note: `src/aiplatform/pipeline_engine/calc.py` is already on your base branch (from tg1g-only-numbers). Edit that file. Do not create a new one.
