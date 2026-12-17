---
id: vr2-rollup
kind: feature
priority: 41
steps: 110
minutes: 45
data_class: public
depends_on: [vr1t-area-items-tests]
allowed_paths:
  - src/aiplatform/vault/rollup.py
  - tests/aiplatform/test_vault_rollup_json.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_rollup_json.py tests/aiplatform/test_vault_interfaces.py
  - python -m pytest -q tests/aiplatform/test_vault_rollup.py
  - ruff check src/aiplatform/vault/rollup.py tests/aiplatform/test_vault_rollup_json.py
  - ruff format --check src/aiplatform/vault/rollup.py tests/aiplatform/test_vault_rollup_json.py
---
# Vault rollups: write `rollup` and `to_json`

## Goal
Write `rollup` and `to_json` in `src/aiplatform/vault/rollup.py` exactly as their docstrings
say, and tests in a new file `tests/aiplatform/test_vault_rollup_json.py`. Then delete the
`_not_written` helper and the `NoReturn` import from that file (nothing uses them after).

## How to work
- Read `sed -n 1,50p src/aiplatform/vault/rollup.py`, then
  `grep -n "def rollup\|def to_json" src/aiplatform/vault/rollup.py` and read each function.
  Call `area_items` (already written); do not read or change its body.
- Build test data with the real index: `idx = Index(sqlite3.connect(":memory:",
  isolation_level=None)); idx.migrate()`, then `idx.upsert(Note(...), body, mtime)` with
  `from aiplatform.vault.notes import Note, Task` and
  `from aiplatform.tool_server.identity import DataClass`. Read the `Note` and `Task`
  dataclasses with `grep -n "class Note" -A 22 src/aiplatform/vault/notes.py` and
  `grep -n "class Task" -A 9 src/aiplatform/vault/notes.py`, and the schema with
  `sed -n 1,50p src/aiplatform/vault/index.py`.
- Replace ONLY the `_ = (...)` and `_not_written("...")` lines of the function(s) you write.
  Do not change docstrings, signatures, constants or other functions:
  `tests/aiplatform/test_vault_interfaces.py` pins them and fails if you do.
- Standard library only. Small private helpers are fine (keep ruff's complexity under 10).
- Every test has a one-line docstring and `-> None`, and checks exact values.
- Run `ruff format` on your files before finishing.

## Tests (about 7)
1. Notes in areas "home-yard" and "career" give exactly those two keys, sorted.
2. A note without an area appears under "".
3. An empty index gives {}.
4. `to_json` output passes `json.dumps(..., allow_nan=False)` and has the documented shape.
5. Dates become ISO strings; a missing due is None; tuples become lists.
6. `json.loads(json.dumps(to_json(r)))` equals `to_json(r)`.
7. last_activity None stays None.
