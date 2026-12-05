---
id: c1c-obligation-recurrence
kind: boilerplate
allowed_paths:
  - src/aiplatform/personal/recurrence.py
  - tests/aiplatform/test_personal_recurrence.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_recurrence.py
  - ruff check src/aiplatform/personal/recurrence.py tests/aiplatform/test_personal_recurrence.py
  - ruff format --check src/aiplatform/personal/recurrence.py tests/aiplatform/test_personal_recurrence.py
  - mypy src/aiplatform/personal/recurrence.py
  - pydoclint src/aiplatform/personal/recurrence.py
---
# Compute when a date-based obligation is next due

## Goal
An obligation (spec 20.3) recurs by an iCalendar RRULE and creates a case when it comes due,
`lead_days` before its due date. The `obligations` table (`src/aiplatform/personal/schema.py`)
stores `rule`, `lead_days`, `last_done` and `next_due` as text, but nothing computes `next_due`.
The repository has no `dateutil`, so implement the small subset of RRULE we use, with the
standard library only.

## How to work
- Read only `sed -n 1,30p src/aiplatform/personal/store.py` for the house style (module docstring,
  Google-style docstrings with Args/Returns/Raises). Do not read other files.
- Write the module first, then the tests in two parts, running pytest after each part.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix` on both files.

## Do
Create `src/aiplatform/personal/recurrence.py` with a module docstring naming spec 20.3, and:

1. `class RuleError(ValueError)`: a rule this module cannot read.
2. `@dataclass(frozen=True) class Rule` with fields `freq: str` (one of `"DAILY"`, `"WEEKLY"`,
   `"MONTHLY"`, `"YEARLY"`), `interval: int = 1`, `by_month_day: int | None = None`.
3. `def parse(text: str) -> Rule`: reads `FREQ=MONTHLY;INTERVAL=3;BYMONTHDAY=15` style text
   (optional leading `RRULE:`, parts in any order, names case-insensitive). Raise `RuleError` for:
   no FREQ; a FREQ outside the four; INTERVAL not a whole number of at least 1; BYMONTHDAY not
   1 to 31; BYMONTHDAY with a FREQ other than MONTHLY or YEARLY; any other part name (for
   example `BYDAY`, `COUNT`, `UNTIL`), naming the part in the message.
4. `def next_due(rule: Rule, start: date, last_done: date | None = None) -> date`: the first
   occurrence strictly after `last_done`, or the first on or after `start` when `last_done` is
   None. Occurrences are `start` plus whole multiples of the interval:
   - DAILY: `start + k*interval days`; WEEKLY: `start + k*interval*7 days`;
   - MONTHLY: the same day of month as `start` (or `by_month_day` when set), every `interval`
     months from `start`'s month; when that day does not exist in a month, use the month's last
     day (Jan 31 monthly gives Feb 28 or 29, then Mar 31);
   - YEARLY: the same month and day as `start` every `interval` years; Feb 29 falls back to Feb 28
     in a non-leap year.
   Find the occurrence by stepping k = 0, 1, 2, ...; for DAILY and WEEKLY compute k directly
   instead of looping when `last_done` is far after `start`.
5. `def due_soon(next_due: date, lead_days: int, today: date) -> bool`: true when
   `today >= next_due - timedelta(days=lead_days)`.

Create `tests/aiplatform/test_personal_recurrence.py` (one-line module docstring naming spec 20.3,
plain functions, `pytest.mark.parametrize` where it fits, one-line docstring each) covering:
parse of `"RRULE:freq=monthly;interval=3;bymonthday=15"` gives `Rule("MONTHLY", 3, 15)`; each
`RuleError` case above (parametrize); DAILY interval 2 from 2026-01-01 with last_done 2026-01-04
gives 2026-01-05; WEEKLY from 2026-01-01 with last_done None gives 2026-01-01 and with last_done
2026-01-01 gives 2026-01-08; WEEKLY interval 1 with last_done 2027-01-01 gives the right date
(compute it in the test with `timedelta`); MONTHLY from 2026-01-31: last_done None gives 2026-01-31,
last_done 2026-01-31 gives 2026-02-28, last_done 2026-02-28 gives 2026-03-31; MONTHLY with
`by_month_day=15` from 2026-01-20 gives 2026-02-15 when last_done is None (the first 15th on or
after start); MONTHLY interval 3 from 2026-01-10 with last_done 2026-01-10 gives 2026-04-10;
YEARLY from 2024-02-29 with last_done 2024-02-29 gives 2025-02-28; `due_soon` true on the day the
lead time starts and false the day before.

## Do not
Change any other file. No third-party imports. Do not touch the schema or the store.

## Done when
Every command under `checks` passes.
