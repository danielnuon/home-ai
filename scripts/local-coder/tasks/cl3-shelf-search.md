---
id: cl3-shelf-search
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [cl1-shelf-store]
allowed_paths:
  - src/aiplatform/pipeline_engine/memory_ops.py
  - src/aiplatform/history/index.py
  - tests/aiplatform/test_cl3_shelf_search.py
checks:
  - python -m pytest -q tests/aiplatform/test_cl3_shelf_search.py tests/aiplatform/test_engine_memory_ops.py tests/aiplatform/test_history_index.py tests/aiplatform/test_history_search.py
  - ruff check src/aiplatform/pipeline_engine/memory_ops.py src/aiplatform/history/index.py tests/aiplatform/test_cl3_shelf_search.py
  - ruff format --check src/aiplatform/pipeline_engine/memory_ops.py src/aiplatform/history/index.py tests/aiplatform/test_cl3_shelf_search.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/memory_ops.py src/aiplatform/history/index.py
  - pydoclint src/aiplatform/pipeline_engine/memory_ops.py src/aiplatform/history/index.py
---
# Chat list: a deleted chat is out of the search

## Goal
1. src/aiplatform/history/index.py, `HistoryIndex.__init__`, after `migrate(conn)`: `conn.execute("PRAGMA secure_delete = ON")` and `conn.execute("INSERT INTO entries(entries, rank) VALUES('secure-delete', 1)")`, so that removed words don't linger in the file.
2. src/aiplatform/pipeline_engine/memory_ops.py, class `MemoryOps`:
   - `__init__` ends with `self.hidden: Callable[[str], bool] = lambda _thread_id: False`, with the comment "Whether a chat is deleted (decision 272); set where the engine is put together."
   - `index` keeps its first check of the turn's state and then calls a new `def reindex(self, thread_id: str) -> None`, "Index a chat's words again, or take them out when it is deleted or gone." The whole of `reindex` runs inside `with self._lock:`, reading the thread included: a chat that is None or hidden is removed with `self.history.remove(thread_id)`, any other is indexed as `index` does today. A deletion then either is seen here or waits and removes what was written.
   - Add `def unindex(self, thread_id: str) -> None`, "Take a chat out of the past-chat search; an unknown id changes nothing.": `self.history.remove(thread_id)` under `self._lock`.
   - `_search` leaves out hits whose thread is hidden.
   - `_titles` leaves out hidden threads, so Memory has no link to a deleted chat.
   - `_owner_message` treats a hidden thread like one that isn't there.

## Tests
Create tests/aiplatform/test_cl3_shelf_search.py. Take `MemoryOps` with in-memory databases as tests/aiplatform/test_engine_memory_ops.py makes it, and a set `gone` with `ops.hidden = gone.__contains__`.
- A finished turn is found by `history.search`; after `gone.add(id)` and `unindex(id)` it isn't, and the index's `entries` and `threads` have no row of it.
- A turn that finishes in a hidden chat isn't indexed. A chat hidden without `unindex` isn't in the hits either.
- `gone.clear()` and `reindex(id)` bring it back with its present title.
- `reindex` and `unindex` of an unknown id change nothing; a temporary chat is never indexed.
- A deletion in the middle: patch `store.turns` so that it starts a thread which does `gone.add(id)` and `unindex(id)`, and let `reindex` finish; once that thread has ended the chat has no rows.
- A note saved from a chat stays in `memory.list` after the chat is hidden, and `threads` no longer names the chat. `memory.save` from a hidden chat is refused with "That conversation isn't there."
- With a file database, a word that was indexed and removed isn't in the file's bytes.

## Read only these
- `sed -n '/    def __init__/,/    def ops/p;/    def _titles/,/    def _undo_until/p;/    def _owner_message/,/    def _edit/p;/    # Past chats/,$p' src/aiplatform/pipeline_engine/memory_ops.py`
- `sed -n '/^class HistoryIndex/,/    def index_thread/p;/    def remove/,/    def search/p' src/aiplatform/history/index.py`
- `sed -n '1,80p' tests/aiplatform/test_engine_memory_ops.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
