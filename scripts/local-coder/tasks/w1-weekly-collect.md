---
id: w1-weekly-collect
kind: boilerplate
priority: 30
allowed_paths:
  - src/aiplatform/personal/weekly.py
  - tests/aiplatform/test_personal_weekly.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_weekly.py
  - ruff check src/aiplatform/personal/weekly.py tests/aiplatform/test_personal_weekly.py
  - ruff format --check src/aiplatform/personal/weekly.py tests/aiplatform/test_personal_weekly.py
  - mypy src/aiplatform/personal/weekly.py
---
# Implement and test the weekly review's four queries

## Goal
`src/aiplatform/personal/weekly.py` (spec 20.13) has its interface written: `collect_weekly`
works, but `stale_cases`, `renewals`, `open_leads` and `rules_to_confirm` raise
`NotImplementedError` (through `_not_written()`). Implement those four from their docstrings, each as one SQL query over
`personal.db`, and test them. Leave `render_weekly`, `weekly_summary` and `_not_written` alone: a later task
does those.

## How to work
- Read `src/aiplatform/personal/weekly.py` in full, then only the `CREATE TABLE` statements for
  `cases`, `assets`, `documents`, `leads` and `rules` in `src/aiplatform/personal/schema.py`,
  and lines 1-60 of `tests/aiplatform/test_personal_brief.py` for the test helpers' style.
- Implement first and run `mypy` on the module; then write the tests in two parts, running
  pytest after each. About 12 short tests.
- Use `?` parameters in SQL, never string formatting of values.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
1. In `weekly.py`, replace the `_not_written()` body of the four query functions with
   the query and the list of `Item`s its docstring describes. Do not change any signature,
   docstring, constant or the other functions.
2. Create `tests/aiplatform/test_personal_weekly.py` (one-line module docstring naming spec
   20.13, plain functions with `-> None` and one-line docstrings). Use this setup verbatim:

```python
TODAY = dt.date(2026, 12, 13)


def day(offset: int) -> str:
    """The date ``offset`` days from TODAY, as stored (with a time part)."""
    return (TODAY + dt.timedelta(days=offset)).isoformat() + "T09:00:00Z"


@pytest.fixture
def conn() -> sqlite3.Connection:
    """A migrated in-memory personal.db with principals me (self) and mom (parent)."""
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    migrate(db)
    db.execute("INSERT INTO principals VALUES ('me', 'Me', 'self', NULL)")
    db.execute("INSERT INTO principals VALUES ('mom', 'Mom', 'parent', NULL)")
    return db
```

   with `import datetime as dt`, `import sqlite3`, `import pytest`,
   `from aiplatform.personal import weekly`, `from aiplatform.personal.brief import Item` and
   `from aiplatform.personal.store import Records, migrate`. Insert rows with plain
   `conn.execute("INSERT INTO cases (...) VALUES (...)", (...))`, naming the columns.

Cover:
- `stale_cases`: an open case updated `day(-14)` is stale (the cutoff is inclusive); one
  updated `day(-13)` is not; a `done` and a `cancelled` case updated `day(-30)` are not; a
  `waiting_on_third_party` case updated `day(-20)` is. The item is
  `Item(title, updated, id, domain)` exactly.
- `renewals`: an asset with `warranty_end` `day(30)` and one with `day(-30)` are in, `day(31)`
  and `day(-31)` are out; a NULL `warranty_end` is out. A document with `kind` NULL and
  `expires` `day(5)` gives title `"Document expires"`; with kind `"passport"` gives
  `"passport expires"`. (Documents need `path` and a 64-character `sha256`, e.g. `"0" * 64`.)
- `open_leads`: statuses `"new"` and `"Contacted"` are open; `"won"`, `"Lost"` and `"CLOSED"`
  are not (`pytest.mark.parametrize` for the closed ones).
- `rules_to_confirm`: a rule with `confirmed = 0` gives
  `Item("routing rule from owner_correction", created, id)`; a confirmed one is left out.
- `collect_weekly(Records(conn), TODAY)`: `date == "2026-12-13"`, sections sorted by `when`
  then title, `budget == weekly.BUDGET_NOT_BUILT`; on an empty database every section is `()`.

## Edge cases
From `docs/quality/edge-cases/` read only `dates-and-times.md`, and cover its boundary
entries that apply to an inclusive day cutoff (the `day(-14)`/`day(-13)` and `day(30)`/`day(31)`
pairs above are the minimum).

## Do not
Change any other file, any signature or docstring in `weekly.py`, or `render_weekly` and
`weekly_summary`.

## Done when
Every command under `checks` passes.
