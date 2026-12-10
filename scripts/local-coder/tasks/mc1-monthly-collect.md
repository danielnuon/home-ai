---
id: mc1-monthly-collect
kind: fix
priority: 40
allowed_paths:
  - src/aiplatform/personal/monthly.py
  - tests/aiplatform/test_personal_monthly_collect.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_monthly_collect.py
  - ruff check src/aiplatform/personal/monthly.py tests/aiplatform/test_personal_monthly_collect.py
  - ruff format --check src/aiplatform/personal/monthly.py tests/aiplatform/test_personal_monthly_collect.py
  - mypy src/aiplatform/personal/monthly.py
---
# Monthly close: collect

## Goal
`src/aiplatform/personal/monthly.py` (spec 20.9, decision 233): implement `budgets_for` and
`collect` exactly as their docstrings and the `MonthlyClose` docstring say. Test them in a new
file `tests/aiplatform/test_personal_monthly_collect.py`. Leave `render` as a stub (task mc2).

## How to work
- Read only `monthly.py`, `tests/aiplatform/restricted_world.py`, and the signatures (not the
  bodies) of `budget_vs_actual` and `net_worth` in `src/aiplatform/personal/figures.py` and
  `rent_statement` in `src/aiplatform/personal/rent.py` (use `grep -n "^def " <file>`).
- `collect` only calls those three for money; it never adds amounts itself.
- Test setup: `from tests.aiplatform.restricted_world import world, account, txn, balance, lease, ledger`.
  Budgets go in with `r.insert("budgets", {"principal": ..., "category": ..., "cents": ...,
  "start_month": ..., "end_month": ...}, actor="owner")`.
- Keep `_not_written` and the `NoReturn` import: `render` still uses them. Delete the `_ = (...)`
  lines of the two functions you write.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 10). Expected values come from the data the test inserted, never from the
function under test.
1. `budgets_for`: rows starting 2026-01 (Food 50000) and 2026-06 (Food 60000): 2026-05 gives
   50000, 2026-06 and 2026-12 give 60000; a row with `end_month` 2026-03 (Fun 1000) is in for
   2026-03 and absent for 2026-04; another principal's rows never appear.
2. `missing_statements`: account A with a transaction in 2026-11, account B with only a
   `balances` row on 2026-11-30, account C with neither, mom's account D with neither: only C,
   with its institution and `last_imported` None.
3. `uncategorized`: two NULL-category transactions in the month, one categorized, one in
   October, one linked inter-principal (link it with `with r.transaction():` and two
   `r.update` calls, me -500 and mom 500): count is 2.
4. `budget` equals `budget_vs_actual(r.conn, "me", month, budgets_for(...))` (compare
   lines, categories and cents).
5. `budget=` override replaces stored budgets.
6. `net_worth.cents` equals the latest balance on or before the month's last day, and a
   balance on the 1st of the next month is not counted.
7. `rent`: a lease starting 2026-12-01 is absent for 2026-11; a lease ended 2026-10-31 is
   absent for 2026-11; an active lease is present; mom's lease never appears; order by id.
8. `month_end`: 2026-02 → 2026-02-28, 2028-02 → 2028-02-29, 2026-12 → 2026-12-31.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (a principal with no accounts, no budgets, no leases: empty tuples,
  `uncategorized` 0, net worth zero).
- Month boundaries: first and last day in, adjacent days out (tests 3, 6).

## Do not
Change `render`, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
