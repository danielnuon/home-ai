---
id: wd1-item-page
kind: fix
priority: 72
allowed_paths:
  - src/control_center/backends/engine/work_items.py
  - tests/control_center/test_engine_item_page.py
checks:
  - python -m pytest -q tests/control_center/test_engine_item_page.py tests/control_center/test_engine_work_items_card.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
  - ruff check src/control_center/backends/engine/work_items.py tests/control_center/test_engine_item_page.py
  - ruff format --check src/control_center/backends/engine/work_items.py tests/control_center/test_engine_item_page.py
  - mypy src/control_center/backends/engine/work_items.py
---
# Map an engine work item to Brain's item page

## Goal
Implement `to_item_detail` in `src/control_center/backends/engine/work_items.py` exactly as its docstring says. It is the last stub in the file. Tests go in a new file `tests/control_center/test_engine_item_page.py`. Phase 11, decision 236.

## Read
`sed -n '/^GATE_NAMES/,$p' src/control_center/backends/engine/work_items.py` (the constants and the stub). In `src/control_center/contract/work.py` only these classes: `grep -n "class StageEvent\|class GateCheck\|class WorkItemDetail" -A10 src/control_center/contract/work.py`. Do not read `to_work_item`; just call it.

## Do
Add `StageEvent`, `GateCheck` and `WorkItemDetail` to the existing `from control_center.contract.work import ...` line (it already imports `WorkItemDetail`). `GateCheck.state` is a Literal: pass the `GATE_STATE` value with `# type: ignore[arg-type]` if mypy asks.

Build details with this helper (verbatim):

```python
def detail(**over):
    """An item_detail dict, overridden by ``over``."""
    base = {
        "id": "WI-ABC123",
        "product": "demo",
        "title": "Login",
        "risk_class": "R1",
        "state": "active",
        "stage": "D1",
        "stage_lead": "PRD-3",
        "paused": False,
        "progress": "2/11",
        "updated": "2026-12-10T12:00:00+00:00",
        "stages": [
            {
                "stage": "D0",
                "role": "GOV-3",
                "status": "done",
                "started": "t1",
                "finished": "t2",
                "evidence_path": None,
            },
            {
                "stage": "D1",
                "role": "PRD-3",
                "status": "running",
                "started": "t3",
                "finished": None,
                "evidence_path": None,
            },
        ],
        "gates": [
            {"gate": "G1", "status": "passed"},
            {"gate": "G2", "status": "not_reached"},
        ],
        "implementation_allowed": False,
        "budget_usd": 5.0,
        "spent_usd": 0.0,
    }
    return base | over
```
Tests (about 10): the default gives `item.id == "WI-ABC123"` and `item.title == "Login"`; history is `[("D0", "Finished by GOV-3", "t2"), ("D1", "Started by PRD-3", "t3")]` as `(code, text, when)`; gates are `[("G1", "Scope and handoff", "passed", "Passed"), ("G2", "Plan", "waiting", "Waiting for evidence")]` as `(code, name, state, note)` (G2 closes the current stage D1); with `stage "D0"` and gates `G1 not_reached, G2 not_reached`, G1 is `waiting` and G2 is `("todo", "")`; with `stage None` every `not_reached` gate is `todo`; `product` and `review` are None, `diff` and `transcripts` are `[]`; a `returned` stage with `finished "t9"` gives `"Returned by PRD-3"` at `"t9"`; a `done` stage with `finished None` uses `started`; gate `failed` gives `("waiting", "Returned for rework")` and `pending` gives `("waiting", "Waiting for evidence")`; empty `stages` and `gates` give empty lists; an unknown stage status (`"bogus"`) raises `KeyError` and so does an unknown gate status; the result is a `WorkItemDetail`.

## Edge cases (must be tested)
Order is kept: three gates `G1 passed, G2 failed, G3 not_reached` come back in that order.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do.
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists; use `grep -n` and `sed -n` for ranges. Do not read other modules.
- In `to_item_detail`, delete its `_ = detail` line and its `not_written(...)` call. This is the last stub in the file: also delete the `from aiplatform.development._stub import not_written` import. Keep the `# noqa: DOC502` comment (the lookups raise, not the body).
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
