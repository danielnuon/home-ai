---
id: mg2-render-keeps-columns
kind: fix
risk: R2
priority: 5
steps: 95
minutes: 55
data_class: public
gates: [done:vm9-omit-null-fields, done:vm13-readback-results]
allowed_paths:
  - src/aiplatform/vault/migrate.py
  - tests/aiplatform/test_vault_migrate_render.py
  - tests/aiplatform/test_mg2_kept_columns.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg2_kept_columns.py tests/aiplatform/test_vault_migrate_render.py tests/aiplatform/test_vault_interfaces.py
  - ruff check src/aiplatform/vault/migrate.py tests/aiplatform/test_vault_migrate_render.py tests/aiplatform/test_mg2_kept_columns.py
  - ruff format --check src/aiplatform/vault/migrate.py tests/aiplatform/test_vault_migrate_render.py tests/aiplatform/test_mg2_kept_columns.py
  - mypy --follow-imports=silent src/aiplatform/vault/migrate.py
  - pydoclint src/aiplatform/vault/migrate.py
---
# Migration: a moved row loses nothing

## Finding
`render` in src/aiplatform/vault/migrate.py drops columns with no front matter key (principal, last_done, created and others). `KEPT` and the docstring of `render` now say where they go. The code does not do it yet.

## Goal
1. In `render`, after the body text and before the `Migrated from personal.db` line, write one `- <column>: <value>` line for each column in `KEPT[table]` that is in the row, not None and not `""`, in that order. Collapse whitespace with `" ".join(str(value).split())`. Leave out `links_json` when it is `{}`. Put the building of these lines in a private helper `_kept_lines(table, row)`.
2. The title: `" ".join(str(...).split())` before it is used for the path and the heading.
3. The front matter `next_action` (in `_fm_base`): cut to `notes.MAX_VALUE_CHARS` characters, with `from aiplatform.vault import notes` at the top of the file. Do not import the constant itself: tests/aiplatform/test_vault_interfaces.py counts every UPPER_CASE name in this module. Never edit that file, and change no docstring or constant.
4. Statuses of projects and leads: compare `str(...).strip().lower()`; a lead that is `won`, `lost` or `closed` is `done`. Asset details: collapse whitespace in keys and values as in 1.
5. Existing tests in tests/aiplatform/test_vault_migrate_render.py that compare the exact end of a note may need the new lines added to what they expect. Change nothing else in them.
6. Create tests/aiplatform/test_mg2_kept_columns.py.

## Tests
- For each of the five tables, a row with every column of `KEPT[table]` set to a different made-up value: each `- column: value` line is there, in the order of `KEPT[table]`, before the last line `Migrated from personal.db <table> <id>.`.
- The same rows with those columns None, and with them `""`, give no `- column:` line.
- `links_json` of `{}` gives no line; `{"a": "b"}` does.
- A value with a newline and two spaces stays on one line, so a title or value can't start a new heading or line. A title `"Fix\n# roof"` gives the single heading `# Fix # roof`.
- Leads with the status `won`, `Lost`, ` CLOSED ` and `closed` parse with status `done`; `new` with `active`. A project with `Done` gives `done`.
- An asset detail with a newline and `# x` in its value stays on one line.
- An asset name of 200 letters with a 32-character id: the stem has 64 characters.
- A `next_action` of 600 characters: `parse_note` accepts the note, its `next_action` has 500 characters, and the body holds all 600.

## Read only these
- `sed -n 1,80p src/aiplatform/vault/migrate.py`
- `grep -n "def _fm_base" -A30 src/aiplatform/vault/migrate.py`
- `grep -n "^def render" -A72 src/aiplatform/vault/migrate.py`
- `sed -n 1,50p tests/aiplatform/test_vault_migrate_render.py`
- `grep -n "Migrated from" tests/aiplatform/test_vault_migrate_render.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
