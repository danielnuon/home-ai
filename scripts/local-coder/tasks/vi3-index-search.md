---
id: vi3-index-search
kind: feature
priority: 23
steps: 110
minutes: 45
data_class: public
depends_on: [vi2-index-remove]
allowed_paths:
  - src/aiplatform/vault/index.py
  - tests/aiplatform/test_vault_index_search.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_index_search.py
  - ruff check src/aiplatform/vault/index.py tests/aiplatform/test_vault_index_search.py
  - ruff format --check src/aiplatform/vault/index.py tests/aiplatform/test_vault_index_search.py
  - python -m pytest -q tests/aiplatform/test_vault_interfaces.py
---
# Vault index: write Index.search

## Goal
Spec v2 §7.3: one SQLite search index per vault class. Write the body of Index.search in
`src/aiplatform/vault/index.py` exactly as its docstring says, and its tests in a new file `tests/aiplatform/test_vault_index_search.py`.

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
Index three notes first (titles "Roof repair", "Car service", "Tax return"; bodies mention
"roofer quote", "oil change", "receipts").
1. `search("roofer")` returns one Hit with rel, title "Roof repair", and a snippet holding
   "[roofer]".
2. `search("roof OR car")`, `search('"')`, `search("NEAR(a b)")`, `search("a*")`,
   `search("title:x")` never raise (FTS5 syntax is neutralised); `search("roof OR car")`
   finds nothing because all three terms must match.
3. `search("")` and `search("!!! ???")` return `[]`.
4. More than 8 terms: only the first 8 are used (check via a query whose 9th term matches
   nothing, and the result is still found).
5. `limit=0` gives at most 1 result; `limit=1000` at most 50.
6. Two matches come back best first (a note mentioning the term three times ranks above one
   mentioning it once).
7. Hypothesis `@given(st.text(max_size=100))`: search never raises.
After this task, delete the `_not_written` function and the `NoReturn` import from
`src/aiplatform/vault/index.py` (nothing uses them any more).

