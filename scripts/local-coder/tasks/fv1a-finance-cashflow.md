---
id: fv1a-finance-cashflow
kind: fix
priority: 50
allowed_paths:
  - src/aiplatform/personal/finance_view.py
  - tests/aiplatform/test_personal_finance_view_a.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_view_a.py
  - ruff check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_a.py
  - ruff format --check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_a.py
  - mypy src/aiplatform/personal/finance_view.py
---
# Finance page: months and cash flow

## Goal
In `src/aiplatform/personal/finance_view.py` implement `months_ending` and `cash_flow` exactly as their docstrings and the
`CashFlow` docstring say. Test them in a new file `tests/aiplatform/test_personal_finance_view_a.py`.

## How to work
- Read only: `sed -n 1,62p src/aiplatform/personal/finance_view.py` and `sed -n 157,195p src/aiplatform/personal/finance_view.py`. `Figure` (from
  `aiplatform.personal.figures`) is a frozen dataclass `Figure(label: str, principal: str,
  cents: int, formula: str, sources: tuple[str, ...])`.
- Select rows with SQL (`conn.execute(...)`, rows are `sqlite3.Row`); add amounts in Python.
- Test helpers: `from tests.aiplatform.restricted_world import world, account, txn`.
  `r = world()` (principals "me", "mom", "dad"); `account(r, "me", "acct-a")` returns the id;
  `txn(r, account_id, date, cents, payee="Shop", category=None)` returns the id; `r.conn`.
  Link two transactions: `with r.transaction():` then `r.update("transactions", a,
  {"inter_principal_link": b}, actor="t")` and the reverse.
- Do not open any other file unless this spec names it. Do not list or search the repo.
- Write the test file in two or three parts (create, then append).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- Keep `_not_written` and the `NoReturn` import (other stubs still use them). Delete the
  `_ = (...)` line of each function you write.

## Do (about 9 tests; expected values from the inserted data)
1. `months_ending("2026-02", 3)` is `("2025-12", "2026-01", "2026-02")`; count 1 gives the
   month alone; `months_ending("2026-12", 13)[0]` is `"2025-12"`.
2. In: +300000 and +5000 in 2026-11 give money_in.cents 305000, formula
   `"sum of 2 payments in"`, sources sorted `"transactions:<id>"`.
3. Out: -1200 and -800 give money_out.cents 2000.
4. Excluded: 2026-10-31 and 2026-12-01; a linked pair (me -500, mom +500); categories
   `"Transfer"` and `"TRANSFER"`.
5. Mom's transactions never count for me; a principal with nothing gives zero figures with
   no sources.

## Do not
Change other functions, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
