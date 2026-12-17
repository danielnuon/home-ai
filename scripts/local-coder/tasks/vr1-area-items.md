---
id: vr1-area-items
kind: feature
priority: 40
steps: 110
minutes: 45
data_class: public
depends_on: [vi1-index-upsert]
allowed_paths:
  - src/aiplatform/vault/rollup.py
  - tests/aiplatform/test_vault_rollup.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_rollup.py tests/aiplatform/test_vault_interfaces.py
  - ruff check src/aiplatform/vault/rollup.py tests/aiplatform/test_vault_rollup.py
  - ruff format --check src/aiplatform/vault/rollup.py tests/aiplatform/test_vault_rollup.py
---
# Vault rollups: write `area_items`

## Goal
Spec v2 §7.3: Brain's Today and Areas pages show per-area rollups. Write `area_items` in
`src/aiplatform/vault/rollup.py` exactly as its docstring says, and tests in a new file
`tests/aiplatform/test_vault_rollup.py`.

## How to work
- Read `sed -n 1,95p src/aiplatform/vault/rollup.py` (all of the contract). Query
  `index.conn` with SQL and `?` parameters; the tables are `notes` and `tasks`.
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

## Tests (about 10), with `today = date(2026, 12, 17)`
1. An active project with next_action shows in open_projects with that detail.
2. A project due 2026-12-10, status active, is overdue; one with status done is not.
3. A task note due 2026-12-24 is due_soon; 2026-12-25 is not (7 days inclusive).
4. A note with no status and a past due counts as overdue.
5. An open checklist task in a note due 2026-12-01 shows in overdue as
   `"<rel>#L<line>"` with the task text as title and the note title as detail; a done task
   does not.
6. A waiting note shows in waiting.
7. An obligation due 2026-12-25 with lead_days 14 shows with detail "due in 8 days"; with
   lead_days 3 it does not show; due 2026-12-17 gives "due today"; due 2026-12-01 "overdue".
8. Sorting: due dates ascending, notes without due last, ties by rel.
9. Only notes whose area matches are included; last_activity is the largest mtime, or None
   for an area with no notes.
10. 60 overdue notes give 50 items.
