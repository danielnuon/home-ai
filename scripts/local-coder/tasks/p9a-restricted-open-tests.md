---
id: p9a-restricted-open-tests
kind: fix
priority: 30
allowed_paths:
  - tests/aiplatform/test_personal_restricted_a.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_restricted_a.py
  - ruff check tests/aiplatform/test_personal_restricted_a.py
  - ruff format --check tests/aiplatform/test_personal_restricted_a.py
---
# Test the restricted store's guards

## Goal
`src/aiplatform/personal/restricted.py` and the restricted schema (spec 23.5, 20.4,
decision 232) are written. Write tests for them in a new file
`tests/aiplatform/test_personal_restricted_a.py`. Only the test file changes.

## How to work
- Use pytest's `tmp_path` for files. Owner caller: `Caller("owner", owner_command=True)`.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.


## Context limit
An earlier run of this task ran out of context. Keep reads to what is listed, write the test file in two or three parts, and stop once the checks pass.
- Read only `restricted.py` and, in `store.py`, `open_store`, `connect` and `application_id` (use `grep -n` then `sed -n`). Skip `schema.py` and `restricted_world.py`.

## Do
Tests (about 9):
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
8. `is_restricted`: each of the five domains is; `"home"` and `"career"` are not.



## Do not
Change any file other than the test file.

## Done when
Every command under `checks` passes.
