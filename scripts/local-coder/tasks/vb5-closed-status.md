---
id: vb5-closed-status
kind: fix
risk: R1
priority: 12
steps: 50
minutes: 30
data_class: public
depends_on: [vb4t-brief-parity]
allowed_paths:
  - src/aiplatform/personal/vault_brief.py
  - tests/aiplatform/test_vb1_brief_lines.py
  - tests/aiplatform/test_vault_brief_roundtrip.py
checks:
  - python -m pytest -q tests/aiplatform/test_vb1_brief_lines.py tests/aiplatform/test_vault_brief_roundtrip.py tests/aiplatform/test_vb2_principal_groups.py
  - ruff check src/aiplatform/personal/vault_brief.py tests/aiplatform/test_vb1_brief_lines.py tests/aiplatform/test_vault_brief_roundtrip.py
  - ruff format --check src/aiplatform/personal/vault_brief.py tests/aiplatform/test_vb1_brief_lines.py tests/aiplatform/test_vault_brief_roundtrip.py
  - mypy --follow-imports=silent src/aiplatform/personal/vault_brief.py
  - pydoclint src/aiplatform/personal/vault_brief.py
---
# Vault brief: leave out finished notes by status, not type

## Finding
`note_lines` in src/aiplatform/personal/vault_brief.py starts with `if note.type in _CLOSED: return ()`. `done`, `dropped` and `someday` are values of `note.status`, never of `note.type`. So a finished task or obligation still shows in the brief. Failing case: `Note(rel="tasks/a.md", cls=DataClass.INTERNAL, type="task", title="Fix the roof", status="done", due=today)` returns a `due_cases` item. It must return `()`.

## Goal
The earlier tasks vb1 and vb2 create src/aiplatform/personal/vault_brief.py; it is already in your checkout.

1. In `note_lines`, change that condition to `note.status in _CLOSED`. Change nothing else in the file.
2. In tests/aiplatform/test_vb1_brief_lines.py, replace `test_done_type_excluded`, `test_dropped_type_excluded` and `test_someday_type_excluded` with one test parametrized over kind `"task"` and `"obligation"` and status `"done"`, `"dropped"` and `"someday"`. Each note is due today and is called with `waiting_since=today - timedelta(days=NUDGE_DAYS)`. The result is `()`.
3. In the same file, add a test parametrized over the same two kinds and status `None`, `"active"` and `"waiting"`: a note due today gives exactly one item when `waiting_since` is not passed.
4. In tests/aiplatform/test_vault_brief_roundtrip.py, replace `test_closed_type_excluded` with `test_closed_case_excluded`: `_case_row(status="done", due="2025-01-15T00:00")` goes through `render`, `parse_note` and `note_groups` as in the other tests, and the groups are `()`.

## Read only these
- `sed -n 1,45p src/aiplatform/personal/vault_brief.py`
- `sed -n 1,30p tests/aiplatform/test_vb1_brief_lines.py`
- `grep -n "type_excluded" -A7 tests/aiplatform/test_vb1_brief_lines.py`
- `sed -n 1,42p tests/aiplatform/test_vault_brief_roundtrip.py`
- `grep -n "def test_closed_type_excluded" -A20 tests/aiplatform/test_vault_brief_roundtrip.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
