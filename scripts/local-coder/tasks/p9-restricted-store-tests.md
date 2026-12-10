---
id: p9-restricted-store-tests
kind: fix
priority: 30
max_attempts: 2
allowed_paths:
  - tests/aiplatform/test_personal_restricted.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_restricted.py
  - ruff check tests/aiplatform/test_personal_restricted.py
  - ruff format --check tests/aiplatform/test_personal_restricted.py
---
# Test the restricted store's guards

## Goal
`src/aiplatform/personal/restricted.py` and the restricted schema (spec 23.5, 20.4,
decision 232) are written. Write tests for them in a new file
`tests/aiplatform/test_personal_restricted.py`. Only the test file changes.

## How to work
- Read `restricted.py` (about 140 lines), in `src/aiplatform/personal/store.py` the functions
  `open_store`, `connect`, `application_id` and class `WrongStoreError`, and in
  `src/aiplatform/personal/schema.py` everything from `_R2 = ` to the end. Also
  `tests/aiplatform/restricted_world.py`.
- Use pytest's `tmp_path` for files. Owner caller: `Caller("owner", owner_command=True)`.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 16):
1. `check_access`: restricted scope passes; Owner command passes; neither raises
   `RestrictedAccessError`; Owner command with `stepup_restricted_views=True` raises unless
   `stepped_up=True`; restricted scope passes even with the setting on.
2. `open_restricted` on a new path: file mode is 0o600, `PRAGMA user_version` is 2,
   `application_id` is `RESTRICTED_APPLICATION_ID`, and tables `transactions` and
   `rent_ledger` exist.
3. A refused caller creates no file.
4. Opening twice works (second open keeps version 2).
5. `os.chmod(path, 0o640)` then open raises `RestrictedAccessError`.
6. `open_store(path)` on a restricted file raises `WrongStoreError`; `open_restricted` on a
   file made by `open_store` raises `WrongStoreError`; `open_store` on a new file still has no
   `transactions` table (`RESTRICTED_ONLY` tables never exist in `personal.db`).
7. `restricted_records(conn)` can insert into `transactions`; plain `Records(conn)` raises
   `RecordError` for `transactions`.
8. Principal separation triggers, each raising `sqlite3.IntegrityError` (use `world()`):
   lease with another principal than its unit; changing a lease's principal; tenant with
   another principal than its lease; changing a unit's principal while it has a lease;
   changing an account's principal once it has a transaction (but changing its
   `institution` still works, and so does `r.update` that passes the same principal).
9. Inter-principal links: inserting a transaction with `inter_principal_link` set raises;
   linking two transactions of the same principal raises; amounts that are not exact
   opposites raise; a link to a missing id raises; a correct pair (me -5000, mom 5000) links
   both sides inside `with r.transaction():`.
10. Money columns: `amount_cents = 0` raises; `date="2026-1-5"` raises; `rent_cents=0` raises;
    `due_day=29` raises; `end < start` raises.
11. `one_import_per_file`: two `import_batches` rows with the same account and hash raise.
12. `Records.transaction()` nests: an exception inside an inner `with` rolls back the writes
    of the outer block too.
13. `is_restricted`: each of the five domains is; `"home"` and `"career"` are not.

## Edge cases (spec 8.9.6 rule 2)
- Undo: `r.undo_last()` after linking a pair reverts the second side; the first side keeps
  its link (assert both states).

## Do not
Change any file other than the test file.

## Done when
Every command under `checks` passes.
