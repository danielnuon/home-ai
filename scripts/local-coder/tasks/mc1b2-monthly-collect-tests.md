---
id: mc1b2-monthly-collect-tests
kind: fix
priority: 43
depends_on: [mc1b1-monthly-collect]
allowed_paths:
  - tests/aiplatform/test_personal_monthly_collect_b.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_monthly_collect_b.py
  - ruff check tests/aiplatform/test_personal_monthly_collect_b.py
  - ruff format --check tests/aiplatform/test_personal_monthly_collect_b.py
---
# Monthly close: more collect tests

## Goal
Tests only. `collect` in `src/aiplatform/personal/monthly.py` is written. Add a new file
`tests/aiplatform/test_personal_monthly_collect_b.py` for the cases below. Change no source file.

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
- Do not open any other file unless this spec names it. Do not list or search the repo.
- Write the test file in two or three parts (create, then append).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do (about 5 tests, month "2026-11")
1. `net_worth.cents`: balances 100 on 2026-11-30 and 999 on 2026-12-01 on one account: 100.
2. `rent`: an active lease is present; one starting 2026-12-01 is absent; one ending
   2026-10-31 is absent; mom's lease is absent; order by lease id.
3. A principal with nothing: empty tuples, `uncategorized` 0, `net_worth.cents` 0.

## Done when
Every command under `checks` passes.
