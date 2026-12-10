---
id: fv1b-finance-imports
kind: fix
priority: 51
depends_on: [fv1a-finance-cashflow]
allowed_paths:
  - src/aiplatform/personal/finance_view.py
  - tests/aiplatform/test_personal_finance_view_imports.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_view_imports.py
  - ruff check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_imports.py
  - ruff format --check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_imports.py
  - mypy src/aiplatform/personal/finance_view.py
---
# Finance page: import states

## Goal
In `src/aiplatform/personal/finance_view.py` implement `import_states` exactly as its docstring and the `ImportState` docstring
say. Test it in a new file `tests/aiplatform/test_personal_finance_view_imports.py`.

## How to work
- Read only: `sed -n 1,36p src/aiplatform/personal/finance_view.py`, `sed -n 63,85p src/aiplatform/personal/finance_view.py` and `sed -n 195,211p src/aiplatform/personal/finance_view.py`.
- Tables: `accounts(id, domain, principal, institution, type, last4, ...)`,
  `import_batches(id, account_id, source_file, imported, ...)`.
- Test helpers: `from tests.aiplatform.restricted_world import world, account`;
  `r = world()`; `account(r, "me", "acct-a")` makes a `domain = 'finance'` account. Another
  domain: `r.insert("accounts", {"id": "acct-i", "domain": "investing", "principal": "me",
  "institution": "Broker", "type": "brokerage"}, actor="owner")`. A batch:
  `r.insert("import_batches", {"account_id": a, "source_file": "nov.csv", "source_sha256":
  "a" * 64, "format": "csv", "rows_read": 0, "rows_added": 0, "rows_duplicate": 0,
  "imported": "2026-11-30T10:00:00Z", "actor": "import"}, actor="import")`; use a different
  `source_sha256` per batch of one account.
- Do not open any other file unless this spec names it. Do not list or search the repo.
- Write the test file in two or three parts (create, then append).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- Keep `_not_written` and the `NoReturn` import (other stubs still use them). Delete the
  `_ = (...)` line of each function you write.

## Do (about 7 tests, `today = datetime.date(2026, 12, 10)`)
1. No batch: `"waiting"`, `last_imported` and `last_file` None.
2. Batch imported 35 days before today: `"current"`; 36 days: `"due"`.
3. Two batches: the newer one's `imported` and `source_file`.
4. `institution` and `last4` come from the account.
5. Only finance accounts, only the principal's, sorted by id; none gives `()`.

## Do not
Change other functions, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
