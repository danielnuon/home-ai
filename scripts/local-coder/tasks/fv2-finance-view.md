---
id: fv2-finance-view
kind: fix
priority: 55
depends_on: [fv1b-finance-imports]
allowed_paths:
  - src/aiplatform/personal/finance_view.py
  - tests/aiplatform/test_personal_finance_view_b.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_view_b.py
  - ruff check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_b.py
  - ruff format --check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_b.py
  - mypy src/aiplatform/personal/finance_view.py
---
# Finance page: the view

## Goal
`src/aiplatform/personal/finance_view.py` (decision 236): implement `view` exactly as its
docstring and the `FinanceView` docstring say. Test it in a new file
`tests/aiplatform/test_personal_finance_view_b.py`. Leave `figure_rows` as a stub (task fv3).

## How to work
- Read only `finance_view.py`, `tests/aiplatform/restricted_world.py`, and the signatures
  (not bodies) of `budget_vs_actual` and `net_worth` in `src/aiplatform/personal/figures.py`
  (`grep -n "^def " src/aiplatform/personal/figures.py`).
- `view` adds no money itself: it calls `budget_vs_actual`, `net_worth`, `cash_flow`,
  `months_ending` and `import_states`. The import of `monthly.budgets_for` goes inside the
  `budget is None` branch only if a top-level import would be circular; try top-level first.
- `monthly.budgets_for` may still be a stub on your base: EVERY test passes `budget=`.
- The sparkline's month ends: for an earlier month use `monthly.month_end(month)`; for this
  month use `today.isoformat()`.
- Keep `_not_written` and `NoReturn` (`figure_rows` still uses them). Delete `view`'s `_ = (...)`.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8), `today = datetime.date(2026, 12, 10)` unless said. Expected values come from
the inserted data, never from the function under test.
1. `month` `"2026-12"`, `day` 10, `days_in_month` 31; with today 2028-02-29: 29 of 29.
2. `budget` lines equal `budget_vs_actual(r.conn, "me", "2026-12", budget)` (compare
   category, budget_cents, actual.cents).
3. `net_worth.cents` is the sum of each account's latest balance on or before today; a
   balance dated 2026-12-11 is not counted.
4. `net_worth_spark`: one account with balances 100 on 2026-07-31, 300 on 2026-09-30 and
   600 on 2026-12-05 gives exactly `(100, 100, 300, 300, 300, 600)` (months 2026-07 to
   2026-12; each month's value is as of its last day, December's as of today). A second
   account with only a balance of 50 on 2026-06-15 adds 50 to every value.
5. `cash_flow` has 6 entries, months `2026-07` .. `2026-12` in order, each equal to
   `cash_flow(r.conn, "me", month)`.
6. `imports` equals `import_states(r.conn, "me", today)`.
7. No mixing: mom's accounts, balances and transactions change nothing in me's view.
8. An empty principal: no budget lines (empty `budget={}`), zero net worth, six zero months.

## Edge cases (spec 8.9.6 rule 2)
- Leap day (test 1); a balance one day after today (test 3).

## Do not
Change `figure_rows`, the other functions, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
