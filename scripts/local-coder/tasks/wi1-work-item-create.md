---
id: wi1-work-item-create
kind: fix
priority: 40
allowed_paths:
  - src/aiplatform/development/work_items.py
  - tests/aiplatform/test_development_create.py
checks:
  - python -m pytest -q tests/aiplatform/test_development_create.py tests/aiplatform/test_development_rules.py
  - ruff check src/aiplatform/development/work_items.py tests/aiplatform/test_development_create.py
  - ruff format --check src/aiplatform/development/work_items.py tests/aiplatform/test_development_create.py
  - mypy src/aiplatform/development/work_items.py
---
# Create Pipeline B work items

## Goal
`src/aiplatform/development/work_items.py` (spec 17.3, decision 234): implement
`WorkItems.create` exactly as its docstring says, and test it in a new file
`tests/aiplatform/test_development_create.py`.

## How to work
- Read only: `grep -n "def \|^class\|^ORIGINS" src/aiplatform/development/work_items.py`, then
  `sed -n` the `create` method, `_write`, `new_id`, `get` and `_item`. Do not read
  `record_gate`, `advance`, `reclassify` or `return_to`. In `lifecycle.py` you need only
  `ACCEPTED_CLASSES` and `RiskClassError`.
- Validate every argument BEFORE writing anything, in this order: product, title, origin,
  budget, risk class. Insert inside `with self._write() as conn:`. Store `title.strip()`.
- Fixture (verbatim):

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
```
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.
- Delete the `_ = (...)` line in `create`. Keep `_not_written` (other stubs still use it).

## Do
Tests (about 8):
1. `create("demo", "  Add login  ", "direct", "R1")` returns an id matching `^WI-[0-9A-F]{6}$`;
   `get(id)` has title `"Add login"`, state `active`, `current_stage is None`, `paused is False`,
   `spent_usd == 0`, `created == updated == "2026-12-10T12:00:00+00:00"`.
2. No rows in `stages` or `gates` after create.
3. `budget_usd=2.5` is stored.
4. Empty product, title `"   "`, origin `"email"`, budget `-0.01`: each raises `ValueError`, and
   `SELECT count(*) FROM work_items` stays 0.
5. `"R2"`, `"R3"` and `"R9"` each raise `lifecycle.RiskClassError`; nothing is written.
6. Two creates give two different ids.
7. `create(..., "R0")` then `items.advance(id)` returns `"D0"` (create leaves the item ready).

## Edge cases
Whitespace-only title, negative zero budget (`-0.0` is allowed: it is not negative), unknown
origin with correct case (`"Direct"` is refused).

## Do not
Change any other method, `lifecycle.py`, `test_development_rules.py` or any signature.

## Done when
Every command under `checks` passes.
