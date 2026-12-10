---
id: t6b-engine-work-tests
kind: tests
priority: 43
depends_on: [t6a-threads-overview]
allowed_paths:
  - tests/control_center/test_engine_work_backend.py
checks:
  - python -m pytest -q tests/control_center/test_engine_work_backend.py
  - ruff check tests/control_center/test_engine_work_backend.py
  - ruff format --check tests/control_center/test_engine_work_backend.py
---
# Test Work's engine backend and the engine's work.board op

## Goal
`EngineWork` in `src/control_center/backends/engine/work.py` serves Work's Threads view from
the engine's `work.board` op (`ChatEndpoints._board` in
`src/aiplatform/pipeline_engine/endpoints.py`) and forwards every other call to the backend it
wraps. Write tests for both in a new file `tests/control_center/test_engine_work_backend.py`.

## How to work
- Read only `EngineWork` in `work.py`, and `ChatEndpoints.__init__`, `handle`, `thread_view` and
  `_board` in `endpoints.py`. Do not open other test files.
- Use fakes, verbatim:

```python
from typing import Any
from datetime import UTC, datetime


class FakeEndpoints:
    def __init__(self, answer: dict[str, Any]) -> None:
        self.answer, self.calls = answer, []

    def handle(self, uid: int, request: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((uid, request))
        return self.answer


class FakeInner:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def directory(self) -> str:
        self.asked.append("directory")
        return "the directory"
```
- For the `work_board` test, build the inner board with the mock world:
  `from control_center.backends.mock.world import build_world`,
  `from control_center.events import EventBus`,
  `from control_center.backends.mock.engine import MockPipelineEngine`,
  `inner = MockPipelineEngine(build_world(EventBus(), live=False))`.
- For the real op, build a store: `from aiplatform.pipeline_engine.store import WorkStore`,
  `store = WorkStore(sqlite3.connect(":memory:"))`, `store.open_thread("atlas", "Pay rent")`.
  Build endpoints without a model: a tiny `class Loop: pass`, then `loop = Loop()`,
  `loop.store = store`, and `ChatEndpoints(loop, Callers(brain=frozenset({7}), adapter=frozenset()), audit)`
  where `audit` is an object with `def emit(self, record): self.records.append(record)`.
  (`from aiplatform.pipeline_engine.endpoints import Callers, ChatEndpoints`.) Use `# type: ignore[arg-type]` where mypy-style typing would need it; mypy does not run on this file.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 9):
1. `EngineWork(FakeInner(), FakeEndpoints({"ok": True, "threads": []})).threads()` gives empty
   lists, and the endpoints were called once with `{"op": "work.board"}` and this process's uid
   (`os.getuid()`).
2. A refused answer `{"ok": False, "error": "forbidden"}` raises
   `control_center.backends.errors.ConflictError` with reason `"forbidden"` (`exc.reason` or
   `str(exc)`: check `BackendError` in `src/control_center/backends/errors.py`, lines 8-15).
3. `directory()` is forwarded: returns `"the directory"` and `FakeInner.asked == ["directory"]`.
4. `resolve_thread("TH-1")`, `reopen_thread("TH-1")` and `move_thread("TH-1", "spark")` each
   raise `ConflictError` whose text equals `NOT_YET` (parametrize with lambdas).
5. `work_board()` over the mock inner backend: the board's `threads` is the engine's (empty
   lists here, while the mock world has threads), and `items`, `ideas` and `leads` equal the
   inner board's.
6. The real `work.board` op with uid 7: answer `ok` is True and has one thread with title
   `"Pay rent"` and `"state": "idle"`.
7. The same op with uid 8 (not Brain) gives `{"ok": False, "error": "forbidden"}` and one audit
   record with `"event": "engine.refused"`.
8. A temporary thread (`store.open_thread("atlas", "Scratch", temporary=True)`) is left out of
   the op's threads; a thread of an unknown lead (`store.open_thread("nobody", "X")`) is left
   out too.
9. End to end: `EngineWork(FakeInner(), endpoints, clock=lambda: datetime(2026, 12, 10, tzinfo=UTC))`
   over the real endpoints with uid patched (`monkeypatch.setattr(os, "getuid", lambda: 7)`
   before constructing) lists `"Pay rent"` under `open`.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (tests 1, 6), C5 (test 8: left-out entries do not break the list).
  The others concern sorting, which t6a tested.

## Do not
Change any file except the new test file.

## Done when
Every command under `checks` passes.
