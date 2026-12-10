---
id: em1-memory-view-contract
kind: implementation
priority: 30
steps: 60
allowed_paths:
  - src/control_center/backends/engine/memory.py
  - tests/control_center/test_engine_memory_view.py
checks:
  - python -m pytest -q tests/control_center/test_engine_memory_view.py
  - ruff check src/control_center/backends/engine/memory.py tests/control_center/test_engine_memory_view.py
  - ruff format --check src/control_center/backends/engine/memory.py tests/control_center/test_engine_memory_view.py
  - mypy src/control_center/backends/engine/memory.py
---
# Map the engine's memory rows to Brain's Memory view

## Goal
Write the bodies of `item_contract` and `overview_contract` in
`src/control_center/backends/engine/memory.py`, and tests in a new file
`tests/control_center/test_engine_memory_view.py`. Leave `search_contract` alone (another task
writes it), so keep `_not_written` in the file.

## How to work
- Read only `src/control_center/backends/engine/memory.py` lines 1-110 (the two docstrings
  say exactly what each field is) and `src/control_center/contract/memory.py` lines 24-75
  (`MemoryItem`, `ForgottenItem`, `MemoryOverview`). Open no other file.
- Delete the `_ = (...)` line and the `_not_written()` call in each of the two functions.
- `PINNED_MAX` comes from `aiplatform.personal.memory` (add
  `from aiplatform.personal.memory import PINNED_MAX`; it is 10).
- Build `MemoryItem(...)` and `MemoryOverview(...)` with keyword arguments; `ForgottenItem` is
  in `control_center.contract.memory`.
- `kind` and `how` are Literal types: mypy accepts a value from a dict lookup only with a
  `# type: ignore[arg-type]` on that line, which is fine.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Test helpers, verbatim

```python
from datetime import UTC, datetime

from aiplatform.personal.memory import PINNED_MAX
from control_center.backends.engine.memory import item_contract, overview_contract


def row(**over: object) -> dict:
    """A memories row as the engine sends it."""
    return {
        "id": "mem_1",
        "scope": "owner",
        "scope_id": None,
        "domain": None,
        "principal": "owner",
        "kind": "fact",
        "text": "Likes window seats",
        "source": "owner_said",
        "source_thread_id": None,
        "source_message_sha256": None,
        "status": "active",
        "supersedes_id": None,
        "pinned": 0,
        "created": "2026-12-10T09:00:00+00:00",
        "updated": "2026-12-10T09:00:00+00:00",
        "last_used": None,
        "use_count": 0,
    } | over
```

## Do
Tests (about 9):
1. Default row: `kind == "note"`, `scope_label == "Everyone"`, `how == "said"`,
   `pinned is False`, `lead_id is None`, `principal == "owner"`, `source is None`,
   `saved_at == datetime(2026, 12, 10, 9, tzinfo=UTC)`, `superseded_by is None`.
2. `kind="avoid"` gives `"avoid"`; `kind="preference"` gives `"note"`.
3. `how` for each source: `learned`, `imported`, `owner_confirmed` -> `confirmed`,
   `closing` -> `said` (parametrize).
4. `source="imported"` gives `source == "from an import"`.
5. `scope="lead", scope_id="spark"` gives `lead_id == "spark"` and
   `scope_label == "One lead only"`.
6. `source_thread_id="TH-1"` with `threads={"TH-1": {"title": "Trip", "lead": "atlas"}}` gives
   title `"Trip"` and `source_lead_id == "atlas"`; with `threads={}` both are None but
   `source_thread_id == "TH-1"`.
7. `superseded_by`: rows `[row(id="mem_1", status="superseded"), row(id="mem_2",
   supersedes_id="mem_1")]` gives `"mem_2"` for the first and None for the second.
8. `pinned=1, use_count=3, last_used="2026-12-10T10:00:00+00:00"` carries over.
9. `overview_contract({"items": [row(), row(id="mem_2")], "paused": True, "threads": {},
   "forgotten": [{"id": "mem_9", "text": "Old", "undo_until":
   "2026-12-10T09:10:00+00:00"}]})`: item ids `["mem_1", "mem_2"]` in that order,
   `paused is True`, `pinned_max == PINNED_MAX`, one forgotten item with that id, text and
   `undo_until == datetime(2026, 12, 10, 9, 10, tzinfo=UTC)`.
