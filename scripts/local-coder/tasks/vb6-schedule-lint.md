---
id: vb6-schedule-lint
kind: fix
risk: R1
priority: 12
steps: 40
minutes: 25
data_class: public
depends_on: [vb3-recurrence-preview]
allowed_paths:
  - src/aiplatform/personal/vault_schedule.py
  - tests/aiplatform/test_vb3_recurrence_preview.py
checks:
  - python -m pytest -q tests/aiplatform/test_vb3_recurrence_preview.py
  - ruff check src/aiplatform/personal/vault_schedule.py tests/aiplatform/test_vb3_recurrence_preview.py
  - ruff format --check src/aiplatform/personal/vault_schedule.py tests/aiplatform/test_vb3_recurrence_preview.py
  - mypy --follow-imports=silent src/aiplatform/personal/vault_schedule.py
  - pydoclint src/aiplatform/personal/vault_schedule.py
---
# Vault schedule: pass the docstring check and prove the closed statuses

## Findings
- `pydoclint src` fails on `project_due` in src/aiplatform/personal/vault_schedule.py with DOC503: the docstring lists `RuleError`, which `recurrence.parse` raises, not this function's own body.
- The closed-status tests pass even when the status check is removed, because their notes have no due date and would return None anyway.

## Goal
The earlier tasks vb3 create src/aiplatform/personal/vault_schedule.py; it is already in your checkout.

1. End the closing line of `project_due`'s docstring with `  # noqa: DOC503 RuleError comes from recurrence.parse`. Keep the docstring text and the code unchanged.
2. In tests/aiplatform/test_vb3_recurrence_preview.py, replace `test_done_returns_none`, `test_dropped_returns_none` and `test_someday_returns_none` with one test parametrized over the three statuses, on an obligation whose `due` is `date(2025, 1, 20)`. The result is None.
3. Add a test that a note of type `"task"` with status `"active"` and that same due date returns None.
4. Remove `test_closed_status_returns_none`: `"closed"` is not a status.

## Read only these
- `cat src/aiplatform/personal/vault_schedule.py`
- `sed -n 1,62p tests/aiplatform/test_vb3_recurrence_preview.py`
- `sed -n 150,169p tests/aiplatform/test_vb3_recurrence_preview.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
