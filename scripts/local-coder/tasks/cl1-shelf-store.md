---
id: cl1-shelf-store
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: []
allowed_paths:
  - src/aiplatform/pipeline_engine/chat_shelf.py
  - tests/aiplatform/test_cl1_shelf_store.py
checks:
  - python -m pytest -q tests/aiplatform/test_cl1_shelf_store.py
  - ruff check src/aiplatform/pipeline_engine/chat_shelf.py tests/aiplatform/test_cl1_shelf_store.py
  - ruff format --check src/aiplatform/pipeline_engine/chat_shelf.py tests/aiplatform/test_cl1_shelf_store.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/chat_shelf.py
  - pydoclint src/aiplatform/pipeline_engine/chat_shelf.py
---
# Chat list: remember what is pinned, archived and deleted

## Goal
In src/aiplatform/pipeline_engine/chat_shelf.py write the bodies of `ChatShelf.state`, `pin`, `archive`, `delete`, `put_back` and `away` exactly as their docstrings say. Leave `gone_at`, `due`, `purge` and `sweep`, and `_not_written`, as they are.
1. Each reads or writes under `self.store.lock`. SQL always uses `?` parameters. A write is one `INSERT INTO chat_shelf (...) VALUES (...) ON CONFLICT(thread_id) DO UPDATE SET ...` that changes only its own columns, so a pin outlives archiving. Times are `self.store.now()`.
2. `archive` and `delete` keep a time that is set already: `COALESCE(chat_shelf.archived_at, excluded.archived_at)`, and the same for `deleted_at`.
3. `delete` first reads the thread with `self.store.thread`; None raises `KeyError(thread_id)`, a kind other than "conversation" raises `ShelfError(NOT_A_CHAT)`. It calls `self.unindex(thread_id)` after the write and after the lock is released, also when the chat was deleted already.
4. `away` answers only rows with `archived_at` or `deleted_at` set.

## Tests
Create tests/aiplatform/test_cl1_shelf_store.py. Make `store = WorkStore(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False), clock)`, where `clock` returns a time the test can move, threads with `store.open_thread("atlas", "Test")`, and `ChatShelf(store, lambda _: False, unindexed.append)`.
- A chat without a row, and an unknown id, have the defaults; `away()` is empty.
- Pin, archive, put back: the pin is still there and the chat isn't in `away()`. Unpinning works.
- Archiving, and deleting, a second time with a later clock keeps the first time.
- `delete` calls unindex with the id, both times. A thread opened with `kind="case"` is refused with NOT_A_CHAT, isn't marked, and unindex isn't called; an unknown id raises KeyError.
- `unindex` runs with the lock free: give an `unindex` that starts another thread which takes `store.lock` with `acquire(timeout=2)`, and assert that it got it.
- A chat that is archived and deleted has both times; `put_back` clears both.
- `state` and `away` of one chat never show another's.
- A second ChatShelf on the same store sees the same rows.

## Read only these
- `cat src/aiplatform/pipeline_engine/chat_shelf.py`
- `sed -n '/^class WorkStore/,/    def threads/p' src/aiplatform/pipeline_engine/store.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
