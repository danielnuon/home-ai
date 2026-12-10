---
id: mc1b-monthly-collect
kind: fix
priority: 42
depends_on: [mc1a-monthly-budgets]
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
`src/aiplatform/personal/monthly.py`: implement `collect` exactly as its docstring and the
`MonthlyClose` and `MissingStatement` docstrings say. Test it in a new file
`tests/aiplatform/test_personal_monthly_collect.py`. Leave `render` as a stub.

## How to work
- Read only lines 1-125 of `monthly.py` (`sed -n 1,125p`). Do not open figures.py, rent.py or
  restricted_world.py: everything you need from them is below.
- Signatures to call (money comes only from these; never add amounts yourself):
  - `figures.budget_vs_actual(conn, principal, month, budget) -> list[BudgetLine]`
  - `figures.net_worth(conn, principal, as_of) -> Figure` (`as_of` is `month_end(month)`)
  - `rent.rent_statement(conn, lease_id, through) -> RentStatement` (`through` is `month`)
- Tables: `accounts(id, principal, institution, last4, ...)`, `transactions(id, account_id,
  date, amount_cents, category, inter_principal_link, ...)`, `balances(account_id, as_of,
  ...)`, `import_batches(account_id, imported, ...)`, `leases(id, principal, start, end, ...)`.
- Test helpers: `from tests.aiplatform.restricted_world import world, account, txn, balance,
  lease, ledger`. `account(r, "me", "acct-a")` returns the id; `txn(r, account_id, date,
  cents, payee="Shop", category=None)`; `balance(r, account_id, as_of, cents)`;
  `lease(r, principal, rent_cents=150000)` makes an active lease starting 2026-01-01 and
  returns its id (change dates with `r.update("leases", lid, {"start": ..., "end": ...},
  actor="owner")`); `ledger(r, lease_id, "2026-11", "charge", 150000)`. Budgets:
  `r.insert("budgets", {"principal": "me", "category": "Food", "cents": 50000,
  "start_month": "2026-01", "end_month": None}, actor="owner")`.
- Keep `_not_written` and `NoReturn` (`render` uses them). Delete `collect`'s `_ = (...)`.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8), month `"2026-11"`. Expected values come from the inserted data.
1. `missing_statements`: A has a transaction on 2026-11-05, B only a balance on 2026-11-30,
   C nothing, mom's D nothing: exactly C, with `institution` "Bank", `last4` None,
   `last_imported` None.
2. `uncategorized`: two NULL-category transactions in November, one categorized, one on
   2026-10-31, and a pair linked inter-principal (`with r.transaction():` two `r.update`
   calls setting `inter_principal_link`, me -500 and mom +500, both NULL category): 2.
3. `budget` lines equal `budget_vs_actual(r.conn, "me", "2026-11", {"Food": 50000})` with a
   stored Food budget of 50000 (compare category, budget_cents, actual.cents).
4. `collect(..., budget={"Fun": 100})` uses the override, not the stored budget.
5. `net_worth.cents`: balances 100 on 2026-11-30 and 999 on 2026-12-01 on one account: 100.
6. `rent`: an active lease is present; one starting 2026-12-01 is absent; one ending
   2026-10-31 is absent; mom's lease is absent; order by lease id.
7. A principal with nothing: empty tuples, `uncategorized` 0, `net_worth.cents` 0.

## Do not
Change `budgets_for`, `render`, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
