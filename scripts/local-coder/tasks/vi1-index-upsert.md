---
id: vi1-index-upsert
kind: feature
priority: 21
steps: 110
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/vault/index.py
  - tests/aiplatform/test_vault_index_upsert.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_index_upsert.py
  - ruff check src/aiplatform/vault/index.py tests/aiplatform/test_vault_index_upsert.py
  - ruff format --check src/aiplatform/vault/index.py tests/aiplatform/test_vault_index_upsert.py
  - python -m pytest -q tests/aiplatform/test_vault_interfaces.py
---
# Vault index: write Index.upsert

## Goal
Spec v2 §7.3: one SQLite search index per vault class. Write the body of Index.upsert in
`src/aiplatform/vault/index.py` exactly as its docstring says, and its tests in a new file `tests/aiplatform/test_vault_index_upsert.py`.

## How to work
- Read ONLY `sed -n 1,75p src/aiplatform/vault/index.py` (schema, Hit, Index.__init__,
  migrate) and the method you write (grep for it and read until the next `def`). For the
  `Note` and `Task` dataclasses read `grep -n "class Note" -A 22 src/aiplatform/vault/notes.py`
  and `grep -n "class Task" -A 9 src/aiplatform/vault/notes.py`. Do not read other files.
- Replace ONLY the two lines `_ = (...)` and `_not_written("...")` in your method(s) with the
  body. Do not change docstrings, SCHEMA, constants or other methods
  (`tests/aiplatform/test_vault_interfaces.py` pins them).
- Standard library only. Use `?` parameters in every SQL statement, never string formatting
  of values.
- Tests use `Index(sqlite3.connect(":memory:", isolation_level=None))` then `.migrate()`, and
  build notes directly, e.g.
  `Note(rel="projects/roof.md", cls=DataClass.INTERNAL, type="project", title="Roof",
  due=date(2026, 12, 20), tasks=(Task("Call", False, 7),))` with
  `from aiplatform.tool_server.identity import DataClass`.

## Tests (one-line docstring and `-> None` each; run `ruff format` on your files)
1. After upsert, `SELECT * FROM notes` has one row with every field (due as "2026-12-20",
   lead_days and priority as integers, mtime as given) and `body` as given.
2. Its tasks are in `tasks` with `done` 0/1 and their lines.
3. Upserting the same rel again with different tasks replaces the row and the tasks (no
   leftovers) and the FTS table has exactly one row for that rel.
4. A row in `problems` for that rel is deleted by upsert.
5. `SELECT rel FROM notes_fts WHERE notes_fts MATCH '"roofer"'` finds a note whose body says
   "roofer".
6. If inserting the tasks fails (simulate by passing a note with two tasks on the same line),
   the call raises sqlite3.IntegrityError and the earlier copy of the note is still there
   unchanged (the transaction rolled back).

