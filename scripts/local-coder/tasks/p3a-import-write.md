---
id: p3a-import-write
kind: fix
priority: 45
allowed_paths:
  - src/aiplatform/personal/finance_import.py
  - tests/aiplatform/test_personal_finance_import_a.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_import_a.py
  - ruff check src/aiplatform/personal/finance_import.py tests/aiplatform/test_personal_finance_import_a.py
  - ruff format --check src/aiplatform/personal/finance_import.py tests/aiplatform/test_personal_finance_import_a.py
  - mypy src/aiplatform/personal/finance_import.py
---
# Import a parsed statement into the restricted store

## Goal
`src/aiplatform/personal/finance_import.py` (spec 20.9, decision 232): implement the stub
`import_statement` exactly as its docstring says (numbered steps 1-5), and test it and
`fingerprints` in a new file `tests/aiplatform/test_personal_finance_import_a.py`.

## How to work
- Do the refusals before the first write. Everything goes inside one
  `with records.transaction():` block, so a failure rolls all of it back.
- `sha = "a" * 64` is a fine test file hash; use `"b" * 64` for a second file.
- Test setup: `from tests.aiplatform.restricted_world import world, account, txn, balance, lease, ledger`. Read `tests/aiplatform/restricted_world.py` (about 90 lines) for their signatures. `world()` gives a `Records` over an in-memory restricted store with principals `me`, `mom` and `dad`; `r.conn` is its connection.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.


## Context limit
An earlier run of this task ran out of context. Keep reads to what is listed, write the test file in two or three parts, and stop once the checks pass.
- Read `finance_import.py`, `tests/aiplatform/restricted_world.py`, and in `store.py` only lines for `Records.transaction`, `insert` and `now` (use `grep -n "def " src/aiplatform/personal/store.py` and `sed -n`). Do not read `schema.py`; the columns are listed in the docstring.

## Do
Tests (about 6):
1. Import of 3 rows into `account(r, "me", "a1")`: result counts 3/3/0, three
   `transactions` rows with `batch_id`, `source_row`, `fingerprint` set and `category` NULL;
   one `import_batches` row with the counts; each transaction has one `record_history` row.
2. The same file hash twice raises `StatementError` containing `"already imported"` and
   writes nothing (row counts unchanged).
3. Unknown account and `fmt="pdf"` raise `StatementError` and write nothing.
4. Balance: a statement with `balance_cents=5000, balance_date="2026-11-30"` adds a
   `balances` row; a second statement with the same date adds no second row.
5. Atomicity: a row with `date="2026-13-45x"` (fails the schema CHECK) makes the import
   raise `sqlite3.IntegrityError` and leaves no batch, no transactions, no history.


## Do not
Change `fingerprints`, `normalized_payee`, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
