---
id: hd2-holdings-import
kind: fix
priority: 55
depends_on: [hd1-holdings-parse]
allowed_paths:
  - src/aiplatform/personal/finance_holdings.py
  - tests/aiplatform/test_personal_holdings_import.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_holdings_import.py
  - ruff check src/aiplatform/personal/finance_holdings.py tests/aiplatform/test_personal_holdings_import.py
  - ruff format --check src/aiplatform/personal/finance_holdings.py tests/aiplatform/test_personal_holdings_import.py
  - mypy src/aiplatform/personal/finance_holdings.py
---
# Holdings import: writing a snapshot

## Goal
`src/aiplatform/personal/finance_holdings.py` (decision 236): implement `import_holdings`
exactly as its docstring says. Test it in a new file
`tests/aiplatform/test_personal_holdings_import.py`. This is the last stub in the file:
delete `_not_written` and the `NoReturn` import.

## How to work
- Read only `finance_holdings.py` and `tests/aiplatform/restricted_world.py`.
- Check everything (account, domain, date with `datetime.date.fromisoformat` plus a
  `len(as_of) == 10` check, day not yet imported) before the first insert, then insert all
  rows inside one `with records.transaction():`.
- Test setup: `from tests.aiplatform.restricted_world import world, account`; an investing
  account is `account(r, "me", "acct-inv", "brokerage")` followed by
  `r.update("accounts", "acct-inv", {"domain": "investing"}, actor="owner")`, or insert it
  directly with `r.insert("accounts", {...})`. Build `ParsedHolding` values directly.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8).
1. Two holdings on 2026-12-01: returns 2; rows read back with every field equal to the input,
   `source_file` and `as_of` set.
2. Each insert has a history row:
   `SELECT count(*) FROM record_history WHERE table_name = 'holdings'` is 2.
3. Same account and day again: refused, row count unchanged. Another day: accepted.
4. Unknown account, a `"finance"` account, `as_of` `"2026-13-01"`, `"2026-12-1"`, `""`:
   refused, nothing written.
5. All or none: a second holding whose ticker violates the table's CHECK (lower-case, built
   directly as `ParsedHolding("abc", ...)`) makes the call raise and leaves no row from the first.
6. Empty tuple: returns 0 and writes nothing (and a later import of that day is still allowed).

## Edge cases (spec 8.9.6 rule 2)
- Atomicity (test 5); duplicate snapshot (test 3).

## Do not
Change the parser functions, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
