---
id: p3-finance-import
kind: fix
priority: 45
max_attempts: 2
allowed_paths:
  - src/aiplatform/personal/finance_import.py
  - tests/aiplatform/test_personal_finance_import.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_import.py
  - ruff check src/aiplatform/personal/finance_import.py tests/aiplatform/test_personal_finance_import.py
  - ruff format --check src/aiplatform/personal/finance_import.py tests/aiplatform/test_personal_finance_import.py
  - mypy src/aiplatform/personal/finance_import.py
---
# Import a parsed statement into the restricted store

## Goal
`src/aiplatform/personal/finance_import.py` (spec 20.9, decision 232): implement the stub
`import_statement` exactly as its docstring says (numbered steps 1-5), and test it and
`fingerprints` in a new file `tests/aiplatform/test_personal_finance_import.py`.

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

## Do
Tests (about 12):
1. `fingerprints`: two identical rows give two different keys; the same rows in another
   list give the same keys; payee `"  COFFEE   shop "` and `"coffee shop"` give the same key.
2. Import of 3 rows into `account(r, "me", "a1")`: result counts 3/3/0, three
   `transactions` rows with `batch_id`, `source_row`, `fingerprint` set and `category` NULL;
   one `import_batches` row with the counts; each transaction has one `record_history` row.
3. Overlap: a second statement (different hash) holding 2 rows already imported and 1 new
   row gives `rows_read == 3`, `rows_added == 1`, `rows_duplicate == 2`.
4. Two identical coffees in one statement are both added; a later export with the same two
   adds none; a later export with three identical adds one.
5. The same file hash twice raises `StatementError` containing `"already imported"` and
   writes nothing (row counts unchanged).
6. Unknown account and `fmt="pdf"` raise `StatementError` and write nothing.
7. Balance: a statement with `balance_cents=5000, balance_date="2026-11-30"` adds a
   `balances` row; a second statement with the same date adds no second row.
8. Atomicity: a row with `date="2026-13-45x"` (fails the schema CHECK) makes the import
   raise `sqlite3.IntegrityError` and leaves no batch, no transactions, no history.
9. Hypothesis (`max_examples=100`): a list of up to 20 rows drawn from 3 dates, 3 amounts
   and 2 payees; import it, then import the same rows as a new file (different hash): the
   second import adds 0, and the store holds exactly `len(rows)` transactions.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (empty statement: counts 0/0/0, batch row written), C3 (duplicates,
  tests 3-4).

## Do not
Change `fingerprints`, `normalized_payee`, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
