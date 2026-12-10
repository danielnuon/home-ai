---
id: p3b-import-dedupe-tests
kind: fix
priority: 45
depends_on: [p3a-import-write]
allowed_paths:
  - src/aiplatform/personal/finance_import.py
  - tests/aiplatform/test_personal_finance_import_b.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_import_b.py
  - ruff check src/aiplatform/personal/finance_import.py tests/aiplatform/test_personal_finance_import_b.py
  - ruff format --check src/aiplatform/personal/finance_import.py tests/aiplatform/test_personal_finance_import_b.py
  - mypy src/aiplatform/personal/finance_import.py
---
# Import a parsed statement into the restricted store

## Goal
The function under test is already written by the task this one depends on. Add the tests below in the new test file named under `checks`.

## How to work
- Read only `finance_import.py`, `tests/aiplatform/restricted_world.py`, and in
  `src/aiplatform/personal/store.py` the methods `Records.transaction`, `Records.insert` and
  `Records.now`. In `src/aiplatform/personal/schema.py` read only the `import_batches`,
  `transactions` and `balances` tables (search for `CREATE TABLE import_batches`).
- Do the refusals before the first write. Everything goes inside one
  `with records.transaction():` block, so a failure rolls all of it back.
- `sha = "a" * 64` is a fine test file hash; use `"b" * 64` for a second file.
- Test setup: `from tests.aiplatform.restricted_world import world, account, txn, balance, lease, ledger`. Read `tests/aiplatform/restricted_world.py` (about 90 lines) for their signatures. `world()` gives a `Records` over an in-memory restricted store with principals `me`, `mom` and `dad`; `r.conn` is its connection.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.


## Context limit
An earlier run of this task ran out of context. Keep reads to what is listed, write the test file in two or three parts, and stop once the checks pass.
- `import_statement` is already written; only add tests. Do not read the p3a test file or `store.py`.

## Do
Tests (about 5):
1. `fingerprints`: two identical rows give two different keys; the same rows in another
   list give the same keys; payee `"  COFFEE   shop "` and `"coffee shop"` give the same key.
2. Overlap: a second statement (different hash) holding 2 rows already imported and 1 new
   row gives `rows_read == 3`, `rows_added == 1`, `rows_duplicate == 2`.
3. Two identical coffees in one statement are both added; a later export with the same two
   adds none; a later export with three identical adds one.
4. Hypothesis (`max_examples=100`): a list of up to 20 rows drawn from 3 dates, 3 amounts
   and 2 payees; import it, then import the same rows as a new file (different hash): the
   second import adds 0, and the store holds exactly `len(rows)` transactions.


## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (empty statement: counts 0/0/0, batch row written), C3 (duplicates,
  tests 3-4).

## Do not
Change `fingerprints`, `normalized_payee`, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
