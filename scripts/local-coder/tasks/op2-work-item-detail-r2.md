---
id: op2-work-item-detail-r2
kind: fix
priority: 66
depends_on: [op1-work-item-summary-r2]
allowed_paths:
  - src/aiplatform/pipeline_engine/work_item_ops.py
  - tests/aiplatform/test_work_item_ops_detail.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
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

## Context limit
Two earlier runs ended in format errors. Paste the body below verbatim, write only the 4 tests
listed, run the checks once, and stop when they pass.

Body of `item_detail` (verbatim, replacing its `_ = ...` and `not_written(...)` lines):

```python
    item = items.get(work_item_id)
    gates = [
        lifecycle.GATE_AFTER[stage]
        for stage in lifecycle.path(item.risk_class)
        if stage in lifecycle.GATE_AFTER
    ]
    return {
        **item_summary(item),
        "stages": items.stage_history(item.id),
        "gates": [
            {"gate": gate, "status": items.gate_status(item.id, gate) or "not_reached"}
            for gate in gates
        ],
        "implementation_allowed": items.implementation_allowed(item.id),
        "budget_usd": item.budget_usd,
        "spent_usd": item.spent_usd,
    }
```

## Do
Use the fixture and `through` helper from `tests/aiplatform/test_work_item_ops_summary.py` (copy them). Tests (exactly 4): unknown id raises `KeyError`; an R1 item at D4 lists 9 gates G1..G8 in order with G1-G4 `passed`, the rest `not_reached`, and `implementation_allowed is True`; an R0 item lists only G1, G5a, G5b; `stages` equals `items.stage_history(id)`.

## Edge cases (must be tested)
Covered by task op2b; none here.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, dataclass, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do. An earlier run of this task rewrote the module and was rejected.
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. This is the last stub in the file: also delete the `from aiplatform.development._stub import not_written` import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
