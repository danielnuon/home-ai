---
id: mc1a-monthly-budgets
kind: fix
priority: 40
allowed_paths:
  - src/aiplatform/personal/monthly.py
  - tests/aiplatform/test_personal_monthly_budgets.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_monthly_budgets.py
  - ruff check src/aiplatform/personal/monthly.py tests/aiplatform/test_personal_monthly_budgets.py
  - ruff format --check src/aiplatform/personal/monthly.py tests/aiplatform/test_personal_monthly_budgets.py
  - mypy src/aiplatform/personal/monthly.py
---
# Monthly close: stored budgets

## Goal
`src/aiplatform/personal/monthly.py`: implement `budgets_for` exactly as its docstring says.
Test it and `month_end` in a new file `tests/aiplatform/test_personal_monthly_budgets.py`.
Leave `collect` and `render` as stubs.

## How to work
- Read only lines 1-100 of `monthly.py` (`sed -n 1,100p`). Do not read any other source file.
- Test setup, exactly:
  ```python
  from tests.aiplatform.restricted_world import world

  r = world()  # principals "me", "mom", "dad"
  r.insert(
      "budgets",
      {
          "principal": "me",
          "category": "Food",
          "cents": 50000,
          "start_month": "2026-01",
          "end_month": None,
      },
      actor="owner",
  )
  ```
  `budgets_for(r.conn, "me", "2026-05")`.
- One SQL query selecting the covering rows; pick the latest `start_month` per category in
  Python or SQL.
- Keep `_not_written` and the `NoReturn` import. Delete `budgets_for`'s `_ = (...)` line.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8). Expected values come from the inserted data.
1. Food 50000 from 2026-01 and Food 60000 from 2026-06: 2026-05 gives `{"Food": 50000}`,
   2026-06 and 2026-12 give `{"Food": 60000}`, 2025-12 gives `{}`.
2. Fun 1000 from 2026-01 with `end_month` 2026-03: in for 2026-03, absent for 2026-04.
3. Two categories at once come back together.
4. Mom's rows never appear in me's result.
5. `month_end`: 2026-02 is 2026-02-28, 2028-02 is 2028-02-29, 2026-12 is 2026-12-31,
   2026-04 is 2026-04-30.

## Do not
Change `collect`, `render`, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
