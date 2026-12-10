---
id: op1-work-item-summary-r2
kind: fix
priority: 65
allowed_paths:
  - src/aiplatform/pipeline_engine/work_item_ops.py
  - tests/aiplatform/test_work_item_ops_summary.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_work_item_ops_summary.py
  - ruff check src/aiplatform/pipeline_engine/work_item_ops.py tests/aiplatform/test_work_item_ops_summary.py
  - ruff format --check src/aiplatform/pipeline_engine/work_item_ops.py tests/aiplatform/test_work_item_ops_summary.py
  - mypy src/aiplatform/pipeline_engine/work_item_ops.py
---
# Shape work items for Work's board

## Goal
Implement `item_summary` in `src/aiplatform/pipeline_engine/work_item_ops.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_work_item_ops_summary.py`. Phase 11, decision 235.

## Read
`src/aiplatform/pipeline_engine/work_item_ops.py` (about 50 lines); in `src/aiplatform/development/lifecycle.py` only `path` and `STAGE_LEAD`.

## Do
Fixture and helper (verbatim):
```python
import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.development import lifecycle
from aiplatform.development.work_items import WorkItems


@pytest.fixture
def items() -> WorkItems:
    """A WorkItems over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return WorkItems(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def through(items, wid, until):
    """Advance wid, passing each gate, until stage `until` is running."""
    stage = items.advance(wid)
    while stage != until:
        gate = lifecycle.GATE_AFTER.get(stage or "")
        if gate:
            items.record_gate(wid, gate, "passed", evidence_path=f"docs/work/{wid}/{gate}.md")
        stage = items.advance(wid)
```
Create items with `items.create("demo", "Login", "direct", "R1")`. Tests (about 6): before D0 `stage is None`, `stage_lead is None`, `progress == "0/11"`; at D2 `progress == "3/11"`, `stage_lead == "ARC-1"`; an R0 item at D4 shows `"2/4"`; a done R0 item shows `"4/4"` and state `done`; `paused` is a bool; the dict has exactly the docstring's keys.

## Edge cases (must be tested)
An item whose state is `done` keeps its last stage in `stage`.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, dataclass, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do. An earlier run of this task rewrote the module and was rejected.
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. Other stubs in the file still use `not_written`; keep its import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
