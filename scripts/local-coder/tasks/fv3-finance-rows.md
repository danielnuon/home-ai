---
id: fv3-finance-rows
kind: fix
priority: 60
depends_on: [fv2-finance-view]
allowed_paths:
  - src/aiplatform/personal/finance_view.py
  - tests/aiplatform/test_personal_finance_view_c.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_view_c.py
  - ruff check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_c.py
  - ruff format --check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_c.py
  - mypy src/aiplatform/personal/finance_view.py
---
# Finance page: a figure's rows

## Goal
`src/aiplatform/personal/finance_view.py` (decision 236): implement `figure_rows` exactly as
its docstring, the module docstring (figure ids) and the `SourceLine` and `FigureRows`
docstrings say. Test it in a new file `tests/aiplatform/test_personal_finance_view_c.py`.
This is the last stub in the file: delete `_not_written` and the `NoReturn` import.

## How to work
- Read only `finance_view.py` and `tests/aiplatform/restricted_world.py`.
- Get the figure from `view(conn, principal, today, budget=budget)`; never add money again.
- Read source rows by id with one query per table, joined to `accounts` AND filtered by
  `accounts.principal = principal`, so another principal's row can never be returned.
- Parse `budget-<hex>` with `bytes.fromhex(...).decode()` inside `try`/`except ValueError`
  (also catches `UnicodeDecodeError`): a bad id returns None, never raises.
- EVERY test passes `budget=` (the stored-budget reader may still be a stub on your base).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 10), `today = datetime.date(2026, 12, 10)`.
1. `budget_figure_id("Food")` is `"budget-466f6f64"`; a category `"Café & bar"` round-trips
   through `figure_rows` (title `"Café & bar spending 2026-12"`).
2. A budget line's rows: two Food payments in December; `cents` equals the line's
   `actual.cents`; rows have `text` = payee, `cents` = stored amount (negative), `category`
   `"Food"`, `account` `"Bank"` (no last4) and, after setting `last4` `"1234"`, `"Bank 1234"`.
3. `net-worth` rows are balances: `text` `"Balance"`, `category` None, `day` = `as_of`.
4. `cash-2026-11`: rows are money in then money out; `cents` = in minus out.
5. `cash-2026-05` (outside the six-month span) is None; `cash-2026-13`, `cash-`,
   `budget-zz`, `budget-ff` (invalid UTF-8), `budget-` + hex of a category with no line, and
   `"nope"` are None.
6. `categories`: the principal's distinct non-NULL categories, sorted; mom's categories absent.
7. No mixing: mom's Food payment never appears in me's `budget-466f6f64` rows.

## Edge cases (spec 8.9.6 rule 2)
- Malformed ids (test 5); non-ASCII category (test 1).

## Do not
Change the other functions, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
