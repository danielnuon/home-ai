---
id: c7a-recurrence-properties
kind: tests
allowed_paths:
  - tests/aiplatform/test_personal_recurrence_props.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_recurrence_props.py
  - ruff check tests/aiplatform/test_personal_recurrence_props.py
  - ruff format --check tests/aiplatform/test_personal_recurrence_props.py
---
# Property and oracle tests for obligation recurrence

## Goal
`src/aiplatform/personal/recurrence.py` once passed its own 24 tests and still gave December
28 days. Write `tests/aiplatform/test_personal_recurrence_props.py`: property-based tests that
compare `next_due` with a brute-force reference written a different way, plus the catalog's date
edge cases. Do not change any source file.

## How to work
- Read only `src/aiplatform/personal/recurrence.py`. Nothing else.
- Write the file in two parts (helpers and properties first, then the edge cases), running pytest
  after each.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
One-line module docstring naming spec 20.3 and 8.9.6. Plain test functions with `-> None` and
one-line docstrings. Start the file with these helpers, verbatim:

```python
import calendar
from datetime import date, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.recurrence import Rule, due_soon, next_due

DATES = st.dates(min_value=date(2000, 1, 1), max_value=date(2090, 12, 31))
INTERVALS = st.integers(min_value=1, max_value=14)
MONTH_DAYS = st.one_of(st.none(), st.integers(min_value=1, max_value=31))
GAPS = st.one_of(st.none(), st.integers(min_value=-40, max_value=1200))


def months_between(a: date, b: date) -> int:
    """Whole calendar months from a's month to b's month."""
    return (b.year - a.year) * 12 + b.month - a.month


def occurs_on(rule: Rule, start: date, day: date) -> bool:
    """Brute-force reference: whether ``day`` is an occurrence, judged one day at a time."""
    if day < start:
        return False
    if rule.freq == "DAILY":
        return (day - start).days % rule.interval == 0
    if rule.freq == "WEEKLY":
        return (day - start).days % (7 * rule.interval) == 0
    target = rule.by_month_day or start.day
    last = calendar.monthrange(day.year, day.month)[1]
    if day.day != min(target, last):
        return False
    if rule.freq == "MONTHLY":
        return months_between(start, day) % rule.interval == 0
    return day.month == start.month and (day.year - start.year) % rule.interval == 0


def reference(rule: Rule, start: date, last_done: date | None) -> date:
    """The first occurrence on or after start and after last_done, found by walking days."""
    day = start if last_done is None or last_done < start else last_done + timedelta(days=1)
    while not occurs_on(rule, start, day):
        day += timedelta(days=1)
    return day


def done_after(start: date, gap: int | None) -> date | None:
    """last_done as ``gap`` days after start, or None."""
    return None if gap is None else start + timedelta(days=gap)
```

Then these tests:

1. Property, `@settings(max_examples=200, deadline=None)`, `@given(DATES, INTERVALS, MONTH_DAYS,
   GAPS)`: for `Rule("MONTHLY", interval, day)`, `next_due(rule, start, done_after(start, gap))`
   equals `reference(...)` with the same arguments.
2. Same property for `Rule("YEARLY", interval, day)` with `INTERVALS` limited to 1..4
   (`st.integers(min_value=1, max_value=4)`), `max_examples=100`.
3. Same property for `Rule("DAILY", interval)` and `Rule("WEEKLY", interval)` (two functions).
4. Property: for MONTHLY rules the result is never before `start`, is after `last_done` when
   given, and its day is `min(target, calendar.monthrange(y, m)[1])` where target is
   `by_month_day or start.day` (the `calendar` oracle).
5. Property, `@given(DATES, st.integers(min_value=0, max_value=60), DATES)`:
   `due_soon(due, lead, today)` equals `(due - today).days <= lead`.

Edge cases from `docs/quality/edge-cases/dates-and-times.md` (exact values):

6. D1: `Rule("MONTHLY")` from `date(2026, 11, 30)` with last_done `date(2026, 11, 30)` gives
   `date(2026, 12, 30)`; with `by_month_day=31` from `date(2026, 11, 1)` and last_done
   `date(2026, 11, 30)` it gives `date(2026, 12, 31)`; from `date(2026, 12, 31)` with last_done
   `date(2026, 12, 31)` it gives `date(2027, 1, 31)`.
7. D2: `Rule("MONTHLY")` from `date(2027, 1, 31)` with last_done `date(2027, 1, 31)` gives
   `date(2027, 2, 28)`, and the one after that (last_done `date(2027, 2, 28)`) gives
   `date(2027, 3, 31)` (the day does not drift to 28).
8. D3/D4: `Rule("YEARLY")` from `date(2028, 2, 29)`: last_done `date(2028, 2, 29)` gives
   `date(2029, 2, 28)`; last_done `date(2031, 3, 1)` gives `date(2032, 2, 29)`. Also
   `date(2100, 2, 28)` is what last_done `date(2099, 3, 1)` gives (2100 is not a leap year).
9. D1 with intervals: `Rule("MONTHLY", 5)` from `date(2026, 10, 15)` with last_done
   `date(2026, 10, 15)` gives `date(2027, 3, 15)`.
10. D12: `due_soon(date(2026, 12, 12), 7, date(2026, 12, 5))` is True and
    `due_soon(date(2026, 12, 13), 7, date(2026, 12, 5))` is False.

Not applicable from that file: D5 to D9 and D11 (recurrence works on dates, with no time of day
or time zone); D10 (inputs are `date` objects, not strings).

## Do not
Change any other file. No imports besides the ones above and pytest.

## Done when
Every command under `checks` passes, in under 20 seconds.
