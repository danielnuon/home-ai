---
id: p9b-restricted-trigger-tests
kind: fix
priority: 30
allowed_paths:
  - tests/aiplatform/test_personal_restricted_b.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_restricted_b.py
  - ruff check tests/aiplatform/test_personal_restricted_b.py
  - ruff format --check tests/aiplatform/test_personal_restricted_b.py
---
# Test the restricted store's guards

## Goal
`src/aiplatform/personal/restricted.py` and the restricted schema (spec 23.5, 20.4,
decision 232) are written. Write tests for them in a new file
`tests/aiplatform/test_personal_restricted_b.py`. Only the test file changes.

## How to work
- Use pytest's `tmp_path` for files. Owner caller: `Caller("owner", owner_command=True)`.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.


## Context limit
An earlier run of this task ran out of context. Keep reads to what is listed, write the test file in two or three parts, and stop once the checks pass.
- Read `tests/aiplatform/restricted_world.py` and, in `schema.py`, only the `CREATE TRIGGER` statements (`grep -n "CREATE TRIGGER" -A4`). Skip `restricted.py` and `store.py`.

## Do
Tests (about 6):
1. Principal separation triggers, each raising `sqlite3.IntegrityError` (use `world()`):
   lease with another principal than its unit; changing a lease's principal; tenant with
   another principal than its lease; changing a unit's principal while it has a lease;
   changing an account's principal once it has a transaction (but changing its
   `institution` still works, and so does `r.update` that passes the same principal).
2. Inter-principal links: inserting a transaction with `inter_principal_link` set raises;
   linking two transactions of the same principal raises; amounts that are not exact
   opposites raise; a link to a missing id raises; a correct pair (me -5000, mom 5000) links
   both sides inside `with r.transaction():`.
3. Money columns: `amount_cents = 0` raises; `date="2026-1-5"` raises; `rent_cents=0` raises;
    `due_day=29` raises; `end < start` raises.
4. `one_import_per_file`: two `import_batches` rows with the same account and hash raise.
5. `Records.transaction()` nests: an exception inside an inner `with` rolls back the writes
    of the outer block too.

## Edge cases (spec 8.9.6 rule 2)
- Undo: `r.undo_last()` after linking a pair reverts the second side; the first side keeps
  its link (assert both states).

## Do not
Change any file other than the test file.

## Done when
Every command under `checks` passes.
