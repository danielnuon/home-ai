---
id: op2-work-item-detail
kind: fix
priority: 66
depends_on: [op1-work-item-summary]
allowed_paths:
  - src/aiplatform/pipeline_engine/work_item_ops.py
  - tests/aiplatform/test_work_item_ops_detail.py
checks:
  - python -m pytest -q tests/aiplatform/test_work_item_ops_detail.py
  - ruff check src/aiplatform/pipeline_engine/work_item_ops.py tests/aiplatform/test_work_item_ops_detail.py
  - ruff format --check src/aiplatform/pipeline_engine/work_item_ops.py tests/aiplatform/test_work_item_ops_detail.py
  - mypy src/aiplatform/pipeline_engine/work_item_ops.py
---
# Shape a work item's sheet

## Goal
Implement `item_detail` in `src/aiplatform/pipeline_engine/work_item_ops.py` exactly as its docstring says. It is the last stub in the file. Tests go in a new file `tests/aiplatform/test_work_item_ops_detail.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/pipeline_engine/work_item_ops.py`: both functions. In `work_items.py` only the signatures of `get`, `stage_history`, `gate_status`, `implementation_allowed` (grep for them).

## Do
Use the fixture and `through` helper from `tests/aiplatform/test_work_item_ops_summary.py` (copy them). Tests (about 6): unknown id raises `KeyError`; an R1 item at D4 lists 9 gates G1..G8 in order with G1-G4 `passed` and the rest `not_reached`, and `implementation_allowed is True`; an R0 item lists only G1, G5a, G5b; a failed gate shows `failed`; `stages` equals `items.stage_history(id)`; the summary keys are all present.

## Edge cases (must be tested)
After `items.return_to(wid, "D2", evidence_path=f"docs/work/{wid}/dcr.md")` from D4, G4 shows `pending` and G3 `failed`.

## Rules
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. This is the last stub in the file: also delete the `from aiplatform.development._stub import not_written` import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
