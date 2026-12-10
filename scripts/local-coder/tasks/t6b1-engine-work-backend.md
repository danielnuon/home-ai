---
id: t6b1-engine-work-backend
kind: tests
priority: 44
depends_on: [t6a-threads-overview]
allowed_paths:
  - tests/control_center/test_engine_work_backend.py
checks:
  - python -m pytest -q tests/control_center/test_engine_work_backend.py
  - ruff check tests/control_center/test_engine_work_backend.py
  - ruff format --check tests/control_center/test_engine_work_backend.py
---
# Test Work's engine backend with fakes

## Goal
`EngineWork` in `src/control_center/backends/engine/work.py` serves Work's Threads view from
the engine's `work.board` op and forwards every other call to the backend it wraps. Write
tests for it with fakes in a new file `tests/control_center/test_engine_work_backend.py`.
(Split from t6b, whose prompt outgrew the context: do not read any other file.)

## How to work
- Read only the `EngineWork` class in `work.py` (from `class EngineWork` to the end of the
  file). Do not open `endpoints.py`, `chat.py` or any test file.
- `EngineWork.threads()` calls `endpoints.handle(os.getuid(), {"op": "work.board"})`; an answer
  `{"ok": True, "threads": []}` gives three empty lists.
- `ConflictError` is `control_center.backends.errors.ConflictError`; its `.reason` attribute
  holds the message.
- Fakes, verbatim:

```python
import os
from typing import Any

import pytest

from control_center.backends.engine.work import NOT_YET, EngineWork
from control_center.backends.errors import ConflictError


class FakeEndpoints:
    def __init__(self, answer: dict[str, Any]) -> None:
        self.answer = answer
        self.calls: list[tuple[int, dict[str, Any]]] = []

    def handle(self, uid: int, request: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((uid, request))
        return self.answer


class FakeInner:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def directory(self) -> str:
        self.asked.append("directory")
        return "the directory"


OK_EMPTY = {"ok": True, "threads": []}
```
- For the board test use the mock backend:
  `from control_center.backends.mock.engine import MockPipelineEngine`,
  `from control_center.backends.mock.world import build_world`,
  `from control_center.events import EventBus`,
  `inner = MockPipelineEngine(build_world(EventBus(), live=False))`. Its own board has threads
  (`len(inner.work_board().threads.open) == 8`).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 7):
1. `threads()` with `OK_EMPTY` gives empty `open`, `recently_resolved` and `archived`, and the
   endpoints saw exactly `[(os.getuid(), {"op": "work.board"})]`.
2. An answer `{"ok": False, "error": "forbidden"}` raises `ConflictError` with
   `reason == "forbidden"`; `{"ok": False, "error": "refused", "reason": "nope"}` gives
   `reason == "nope"`.
3. `directory()` is forwarded: it returns `"the directory"` and `FakeInner.asked ==
   ["directory"]`.
4. `resolve_thread("TH-1")`, `reopen_thread("TH-1")` and `move_thread("TH-1", "spark")` each
   raise `ConflictError` with `reason == NOT_YET` (parametrize with lambdas taking the
   `EngineWork`).
5. `work_board()` over the mock inner backend with `OK_EMPTY`: `board.threads.open == []`,
   and `board.items`, `board.ideas` and `board.leads` equal `inner.work_board()`'s.
6. A clock passed as `clock=lambda: datetime(2026, 12, 10, tzinfo=UTC)` is used: with one
   resolved thread view whose `resolved_at` is two days before, it is under
   `recently_resolved`; with the clock 30 days later it is under `archived`. Build the view
   with this dict, verbatim:
   `{"id": "TH-9", "title": "Old", "lead": "atlas", "kind": "conversation", "state": "resolved", "data_class": "internal", "temporary": False, "learn": True, "parent_thread": None, "created": "2026-12-01T09:00:00+00:00", "last_activity": "2026-12-08T09:00:00+00:00", "outcome": "done", "resolved_at": "2026-12-08T09:00:00+00:00", "archived_at": None, "blocked_code": None, "waiting_on": None, "sessions": []}`
7. A missing attribute on the inner backend raises `AttributeError` (for example
   `EngineWork(FakeInner(), FakeEndpoints(OK_EMPTY)).live_tasks`).

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (tests 1, 5). Sorting is tested in t6a; the others do not apply.

## Do not
Change any file except the new test file.

## Done when
Every command under `checks` passes.
