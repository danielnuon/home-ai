---
id: bw2-work-card
kind: fix
priority: 71
depends_on: [bw1-stage-rail]
allowed_paths:
  - src/control_center/backends/engine/work_items.py
  - tests/control_center/test_engine_work_items_card.py
checks:
  - python -m pytest -q tests/control_center/test_engine_work_items_card.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
  - ruff check src/control_center/backends/engine/work_items.py tests/control_center/test_engine_work_items_card.py
  - ruff format --check src/control_center/backends/engine/work_items.py tests/control_center/test_engine_work_items_card.py
  - mypy src/control_center/backends/engine/work_items.py
---
# Map engine work items to Work cards

## Goal
Implement `to_work_item` in `src/control_center/backends/engine/work_items.py` exactly as its docstring says. It is the last stub in the file. Tests go in a new file `tests/control_center/test_engine_work_items_card.py`. Phase 11, decision 236.

## Read
`src/control_center/backends/engine/work_items.py`. In `src/control_center/contract/work.py` only the `WorkItem` class (`grep -n "class WorkItem(" -A30`).

## Do
Build summaries with this helper (verbatim):

```python
def summary(**over):
    """An item_summary dict, overridden by ``over``."""
    base = {
        "id": "WI-ABC123",
        "product": "demo",
        "title": "Login",
        "risk_class": "R1",
        "state": "active",
        "stage": "D2",
        "stage_lead": "ARC-1",
        "paused": False,
        "progress": "3/11",
        "updated": "2026-12-10T12:00:00+00:00",
    }
    return base | over
```
Tests (about 8): the default maps to status `in_progress`/`In progress`, progress `0.27`, `now == "D2 ARC-1"`, `employee_name == "ARC-1"`, department `engineering`, eta `""`, cost `0.0`, product_id `demo`; paused active -> `attention`/`Paused` and employee_state `waiting`; blocked -> `problem` and `blocked`; done R0 `progress "4/4"` -> `1.0`; before D0 (`stage None`, `stage_lead None`, `progress "0/11"`) -> `now == ""`, `employee_name == ""`; `waiting_on_owner` True only for active at D0; the result validates as a `WorkItem` (it is one).

## Edge cases (must be tested)
Progress `"0/4"` -> `0.0`; `"2/3"` -> `0.67`.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do.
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
