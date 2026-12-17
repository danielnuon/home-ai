---
id: vi2-index-remove
kind: feature
priority: 22
steps: 110
minutes: 45
data_class: public
depends_on: [vi1-index-upsert]
allowed_paths:
  - src/aiplatform/vault/index.py
  - tests/aiplatform/test_vault_index_remove.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_index_remove.py
  - ruff check src/aiplatform/vault/index.py tests/aiplatform/test_vault_index_remove.py
  - ruff format --check src/aiplatform/vault/index.py tests/aiplatform/test_vault_index_remove.py
  - python -m pytest -q tests/aiplatform/test_vault_interfaces.py
---
# Vault index: write Index.remove and Index.problem

## Goal
Spec v2 §7.3: one SQLite search index per vault class. Write the body of Index.remove and Index.problem in
`src/aiplatform/vault/index.py` exactly as its docstring says, and its tests in a new file `tests/aiplatform/test_vault_index_remove.py`.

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
1. remove() deletes the note row, its tasks, its FTS row and its problem row.
2. remove() on an unknown rel does nothing and raises nothing.
3. problem() drops an indexed note and stores the message.
4. problem() twice keeps one row with the newest message.
5. A 1000-character message is stored cut to 300 characters.
6. Other notes are untouched by remove() and problem().

