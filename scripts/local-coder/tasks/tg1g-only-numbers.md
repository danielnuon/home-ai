---
id: tg1g-only-numbers
kind: feature
risk: R2
priority: 2
steps: 20
minutes: 25
data_class: public
depends_on: [tg1-f1]
allowed_paths:
  - src/aiplatform/pipeline_engine/calc.py
  - tests/aiplatform/test_tg1g_only_numbers.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg1g_only_numbers.py tests/aiplatform/test_tg1_calc.py tests/aiplatform/test_tg1f_calc_faults.py
  - ruff check src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1g_only_numbers.py
  - ruff format --check src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1g_only_numbers.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1g_only_numbers.py
  - pydoclint src/aiplatform/pipeline_engine/calc.py
---
# The calculator: sums of numbers only, and no rounded whole numbers

## Goal
Two faults are left in `calc.py`. `"a" + "b"` answers `ab`, and a date minus a date answers `1 day, 0:00:00`. A whole number of 29 or 30 digits comes back rounded and looks exact.

Everything is finished. Do the two steps exactly, run the checks, and stop.

## Step 1
Run this script:

```python
from pathlib import Path

path = Path("src/aiplatform/pipeline_engine/calc.py")
text = path.read_text()
pairs = [
    (
        '''    """Evaluate a binary operation."""
    if isinstance(op, (ast.Add''',
        '''    """Evaluate a binary operation; text and dates have none."""
    if not isinstance(left, Decimal) or not isinstance(right, Decimal):
        raise CalcError(CANT)
    if isinstance(op, (ast.Add''',
    ),
    (
        """            if abs(adjusted) > 30:
""",
        """            if adjusted > 27 or adjusted < -30:  # 28 digits is what the sums keep exactly
""",
    ),
]
for old, new in pairs:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
```

## Step 2
Create `tests/aiplatform/test_tg1g_only_numbers.py` with exactly this text:

```python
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
```

## Boundaries
Only the listed paths. Change nothing else in them.

## Done when
All checks pass.

Note: `src/aiplatform/pipeline_engine/calc.py` is already on your base branch (from tg1-calc and tg1-f1). Edit that file. Do not create a new one.
