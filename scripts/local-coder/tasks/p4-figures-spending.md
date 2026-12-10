---
id: p4-figures-spending
kind: fix
priority: 45
max_attempts: 2
allowed_paths:
  - src/aiplatform/personal/figures.py
  - tests/aiplatform/test_personal_figures_spending.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_figures_spending.py
  - ruff check src/aiplatform/personal/figures.py tests/aiplatform/test_personal_figures_spending.py
  - ruff format --check src/aiplatform/personal/figures.py tests/aiplatform/test_personal_figures_spending.py
  - mypy src/aiplatform/personal/figures.py
---
# Spending and budget figures computed in code

## Goal
`src/aiplatform/personal/figures.py` (spec 20.9, 25.2 "figures from code", decision 232):
implement `spending_by_category` and `budget_vs_actual` exactly as their docstrings say,
and test them in a new file `tests/aiplatform/test_personal_figures_spending.py`. Leave
`net_worth` as it is (task p5).

## How to work
- Read only `figures.py` and `tests/aiplatform/restricted_world.py`.
- Every test compares with an independent computation: build the expected numbers in the
  test from the Python list you inserted, never by calling the function under test.
- Test setup: `from tests.aiplatform.restricted_world import world, account, txn, balance, lease, ledger`. Read `tests/aiplatform/restricted_world.py` (about 90 lines) for their signatures. `world()` gives a `Records` over an in-memory restricted store with principals `me`, `mom` and `dad`; `r.conn` is its connection.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.

## Do
Tests (about 12):
1. Two categories, three payments for `me` in 2026-11: each figure's `cents`, `label`,
   `formula` and sorted `sources` (`"transactions:<id>"`).
2. Income (positive amounts) is not spending.
3. Another month (2026-10-31, 2026-12-01) is left out.
4. Principal separation: `mom`'s payments never appear in `me`'s figures and the reverse.
5. A transaction with `inter_principal_link` set is left out on both sides: make the pair
   with `txn` on `me`'s and `mom`'s accounts (-5000 and 5000), then
   `with r.transaction(): r.update(... link a->b ...); r.update(... link b->a ...)`.
6. NULL category counts as `"uncategorized"`.
7. No rows: empty dict.
8. `budget_vs_actual`: budgeted with spending, budgeted with none (zero figure, formula
   `"no payments out"`, no sources), spending with no budget (`budget_cents` 0), sorted by
   category, `remaining_cents` exact (can be negative).
9. `Figure` itself: empty formula, empty principal, non-zero with no sources, and unsorted
   sources each raise `FigureError`; zero with no sources is fine.
10. Hypothesis (`max_examples=100`): random lists of up to 30 (day 1-28, cents
    -100000..100000 not 0, category from 3) for `me` and `mom`; for each principal the sum of
    all category figures equals the sum of `-c` over that principal's negative amounts.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (test 7), C2 (sources sorted regardless of insert order).
- Month boundaries: first and last day of the month are in, adjacent days out (test 3).

## Do not
Change `Figure`, `BudgetLine`, `net_worth`, any other file, or any signature.

## Done when
Every command under `checks` passes.
