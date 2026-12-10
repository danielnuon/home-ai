---
id: em2-past-chat-search-contract
kind: implementation
priority: 31
steps: 50
depends_on: [em1-memory-view-contract]
allowed_paths:
  - src/control_center/backends/engine/memory.py
  - tests/control_center/test_engine_search_contract.py
checks:
  - python -m pytest -q tests/control_center/test_engine_search_contract.py
  - ruff check src/control_center/backends/engine/memory.py tests/control_center/test_engine_search_contract.py
  - ruff format --check src/control_center/backends/engine/memory.py tests/control_center/test_engine_search_contract.py
  - mypy src/control_center/backends/engine/memory.py
---
# Map past-chat search hits to Brain's Search results

## Goal
Write the body of `search_contract` in `src/control_center/backends/engine/memory.py`, delete
the now unused `_not_written` function (and `NoReturn` from the `typing` import), and write
tests in a new file `tests/control_center/test_engine_search_contract.py`.

## How to work
- Read only `src/control_center/backends/engine/memory.py` from `def search_contract` to
  `class EngineMemory` (the docstring says exactly what to build), and
  `src/control_center/contract/today.py` lines 185-207 (`SearchResult`, `SearchSection`,
  `SearchResults`). Open no other file.
- Import `SearchResult` and `SearchSection` from `control_center.contract.today` beside
  `SearchResults`.
- Lead names: `LEAD_NAMES["atlas"] == "Atlas"`, `LEAD_NAMES["spark"] == "Spark"`.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Test helper, verbatim

```python
from control_center.backends.engine.memory import PAST_CHATS, search_contract


def hit(thread: str = "TH-1", lead: str = "atlas", excerpts: list | None = None) -> dict:
    """One hit as the engine's history.search sends it."""
    return {
        "thread": thread,
        "title": "Oil change",
        "lead": lead,
        "state": "resolved",
        "last_activity": "2026-12-10T09:00:00+00:00",
        "excerpts": [{"turn": "TU-1", "text": "Book an [oil] change"}]
        if excerpts is None
        else excerpts,
    }
```

## Do
Tests (about 6):
1. `search_contract("oil", None)` gives `query == "oil"`, `answer is None`, `sections == []`.
2. `{"hits": []}` gives `sections == []`.
3. One hit: one section named `PAST_CHATS` with one result: `id == "TH-1"`,
   `title == "Oil change"`, `meta == "Atlas · Book an [oil] change"`,
   `href == "/chat?lead=atlas&thread=TH-1"`.
4. A hit with `excerpts=[]` gives `meta == "Atlas"`.
5. An unknown lead `"zed"` gives `meta` starting with `"zed · "`.
6. Two hits keep their order (`["TH-2", "TH-1"]` in, the same ids out).
