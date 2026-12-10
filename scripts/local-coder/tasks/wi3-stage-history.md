---
id: wi3-stage-history
kind: fix
priority: 42
depends_on: [wi2-work-item-list]
allowed_paths:
  - src/aiplatform/development/work_items.py
  - tests/aiplatform/test_development_history.py
checks:
  - python -m pytest -q tests/aiplatform/test_development_history.py tests/aiplatform/test_development_rules.py
  - ruff check src/aiplatform/development/work_items.py tests/aiplatform/test_development_history.py
  - ruff format --check src/aiplatform/development/work_items.py tests/aiplatform/test_development_history.py
  - mypy src/aiplatform/development/work_items.py
---
# Show a work item's stage history

## Goal
`src/aiplatform/development/work_items.py` (spec 17.3, decision 234): implement
`WorkItems.stage_history` exactly as its docstring says, and test it in a new file
`tests/aiplatform/test_development_history.py`. This is the last stub in the file.

## How to work
- Read only: `grep -n "def \|^class\|_not_written\|NoReturn" src/aiplatform/development/work_items.py`,
  then `sed -n` the `stage_history` method and `_start_stage`. One parameterised query; order by
  `started`, then `rowid` (stage ids are random, so `id` order is not insertion order; the
  docstring's "then id" means "then insertion order": fix the docstring to say "then insertion
  order").
- Build histories through the real API, with this helper (verbatim):

```python
from aiplatform.development import lifecycle


def through(items, wid, until):
    """Advance wid, passing each gate, until stage `until` is running."""
    stage = items.advance(wid)
    while stage != until:
        gate = lifecycle.GATE_AFTER.get(stage or "")
        if gate:
            items.record_gate(wid, gate, "passed", evidence_path=f"docs/work/{wid}/{gate}.md")
        stage = items.advance(wid)
```
- Create items with `items.create("demo", "T", "direct", "R1")`; use the `items` fixture from
  `tests/aiplatform/test_development_rules.py` (copy its 4 lines). The fixed clock makes every
  `started` equal, so the order test depends on insertion order.
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.
- Delete the `_ = ...` line, then `_not_written` and the `NoReturn` import (no stub uses them now).

## Do
Tests (about 6):
1. Unknown id: `[]`.
2. Before `advance`: `[]`.
3. Through D2: stages `["D0", "D1", "D2"]`, statuses `["done", "done", "running"]`, roles
   `["GOV-3", "PRD-3", "ARC-1"]`, `finished` None only on the last.
4. Each dict has exactly the keys `stage, role, status, started, finished, evidence_path`.
5. After `items.return_to(wid, "D2", evidence_path=f"docs/work/{wid}/dcr.md")` from D4, the D4 row
   is `returned` and the last row is a new running `D2`.
6. Another item's stages never appear.

## Do not
Change any other method, `lifecycle.py`, other test files or any signature.

## Done when
Every command under `checks` passes.
