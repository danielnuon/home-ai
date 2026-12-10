---
id: t6b2-work-board-op
kind: tests
priority: 45
allowed_paths:
  - tests/aiplatform/test_work_board_op.py
checks:
  - python -m pytest -q tests/aiplatform/test_work_board_op.py
  - ruff check tests/aiplatform/test_work_board_op.py
  - ruff format --check tests/aiplatform/test_work_board_op.py
---
# Test the engine's work.board op

## Goal
The engine's `work.board` op (`ChatEndpoints._board` in
`src/aiplatform/pipeline_engine/endpoints.py`) lists every non-temporary thread of the five
leads for Brain's Work page. Test it in a new file `tests/aiplatform/test_work_board_op.py`.
(Split from t6b, whose prompt outgrew the context.)

## How to work
- Do not open `endpoints.py` or any test file; everything you need is here.
- `_board` returns `{"threads": [thread_view(t) ...]}` for each thread whose `lead` is one of
  `atlas`, `foreman`, `spark`, `custodian`, `wayfinder` and whose `temporary` is 0. Each view
  has the keys `id, title, lead, kind, state, data_class, temporary, learn, parent_thread,
  created, last_activity, outcome, resolved_at, archived_at, blocked_code, waiting_on,
  sessions`. Only Brain's uids may call it; anyone else gets `{"ok": False, "error":
  "forbidden"}` and one audit record `{"event": "engine.refused", "op": "work.board", "uid": <uid>}`.
- Setup, verbatim:

```python
import sqlite3
from typing import Any

from aiplatform.pipeline_engine.endpoints import Callers, ChatEndpoints
from aiplatform.pipeline_engine.store import WorkStore


class Audit:
    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    def emit(self, record: dict[str, Any]) -> None:
        self.records.append(record)


class Loop:
    def __init__(self, store: WorkStore) -> None:
        self.store = store


def endpoints() -> tuple[ChatEndpoints, WorkStore, Audit]:
    store = WorkStore(sqlite3.connect(":memory:", check_same_thread=False))
    audit = Audit()
    callers = Callers(brain=frozenset({7}), adapter=frozenset({9}))
    return ChatEndpoints(Loop(store), callers, audit), store, audit  # type: ignore[arg-type]
```
- `store.open_thread("atlas", "Pay rent")` returns the new thread's id; it accepts
  `temporary=True`. To resolve one: `store.resolve(thread_id, "done", "owner")`.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 7):
1. With no threads, uid 7 gets `{"ok": True, "threads": []}`.
2. One thread: one view with `title == "Pay rent"`, `lead == "atlas"`, `state == "idle"`,
   `temporary is False`, `resolved_at is None`, `sessions == []`, and exactly the keys listed
   above.
3. uid 8 gets `{"ok": False, "error": "forbidden"}` and `audit.records == [{"event":
   "engine.refused", "op": "work.board", "uid": 8}]`; the adapter's uid 9 is refused too.
4. A temporary thread is left out; a thread of lead `"nobody"` is left out (open it with
   `store.open_thread("nobody", "X")`; if that raises, insert it with SQL into `threads`
   instead).
5. Threads of different leads are all listed (`atlas`, `spark`, `custodian`).
6. A resolved thread is listed with `state == "resolved"` and a `resolved_at` string.
7. Threads come newest `last_activity` first (open two, then
   `store.conn.execute("UPDATE threads SET last_activity = ? WHERE id = ?", ("2020-01-01T00:00:00+00:00", first))`).

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (tests 1, 2, 5), C5 (test 4: left-out rows do not break the list).

## Do not
Change any file except the new test file.

## Done when
Every command under `checks` passes.
