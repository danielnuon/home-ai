---
id: op2b-work-item-detail-tests-r2
kind: tests
priority: 68
depends_on: [op2-work-item-detail-r2]
allowed_paths:
  - tests/aiplatform/test_work_item_ops_detail_b.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_work_item_ops_detail_b.py
  - ruff check tests/aiplatform/test_work_item_ops_detail_b.py
  - ruff format --check tests/aiplatform/test_work_item_ops_detail_b.py
---
# More tests for the work item sheet

## Goal
Add edge-case tests for `item_detail` in `src/aiplatform/pipeline_engine/work_item_ops.py` (already written; do not change it). Tests go in a new file `tests/aiplatform/test_work_item_ops_detail_b.py`.

## Read
In `src/aiplatform/pipeline_engine/work_item_ops.py`: both functions. In `work_items.py` only the signatures of `get`, `stage_history`, `gate_status`, `implementation_allowed` (grep for them).

## Do
Use the fixture and `through` helper from `tests/aiplatform/test_work_item_ops_summary.py` (copy them). Tests (about 4): a failed gate shows `failed`; after `items.return_to(wid, "D2", evidence_path=f"docs/work/{wid}/dcr.md")` from D4, G4 shows `pending`, G3 `failed` and `implementation_allowed is False`; `budget_usd` and `spent_usd` match the item; every `item_summary` key is present.

## Edge cases (must be tested)
Return-to resets later gates; a paused item is not allowed to implement (`UPDATE work_items SET paused = 1`).

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, dataclass, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do. An earlier run of this task rewrote the module and was rejected.
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.

- Do not change `work_item_ops.py`.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
