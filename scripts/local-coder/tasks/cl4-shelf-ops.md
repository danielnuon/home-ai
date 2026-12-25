---
id: cl4-shelf-ops
kind: feature
risk: R2
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [cl2-purge, cl3-shelf-search]
allowed_paths:
  - src/aiplatform/pipeline_engine/shelf_ops.py
  - tests/aiplatform/test_cl4_shelf_ops.py
checks:
  - python -m pytest -q tests/aiplatform/test_cl4_shelf_ops.py
  - ruff check src/aiplatform/pipeline_engine/shelf_ops.py tests/aiplatform/test_cl4_shelf_ops.py
  - ruff format --check src/aiplatform/pipeline_engine/shelf_ops.py tests/aiplatform/test_cl4_shelf_ops.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/shelf_ops.py
  - pydoclint src/aiplatform/pipeline_engine/shelf_ops.py
---
# Chat list: the operations Brain calls

## Goal
Create src/aiplatform/pipeline_engine/shelf_ops.py, in the shape of `MemoryOps`: module docstring "What the Owner can do with a chat in Brain's list (decision 272). Every op is Brain's (`ChatEndpoints` checks the caller first), and no tool offers any of them to a model.", and class `ShelfOps`.
1. `__init__(self, shelf: ChatShelf, halt: Callable[[str], bool], reindex: Callable[[str], None], audit: AuditSink)`. The store is `shelf.store`.
2. `ops()` gives `chat.rename`, `chat.pin`, `chat.archive`, `chat.put_back`, `chat.delete`, `chat.purge` and `chat.sweep`. All but the last read `request["lead"]` and `request["thread"]` through one helper: a thread that is missing or has another lead is refused with "That chat isn't in this list." The first three and `chat.delete` refuse a deleted chat with the same words.
   - `chat.rename`: the title is `" ".join(str(request.get("title", "")).split())`; empty is refused with NO_TITLE; it is cut to TITLE_CHARS and stripped; `store.set_thread(id, title=title)`, then `reindex(id)`.
   - `chat.pin`: `shelf.pin(id, request["pinned"])`; anything that isn't a bool is refused with "Say whether to pin it."
   - `chat.archive`: `shelf.archive(id)`.
   - `chat.put_back`: `shelf.put_back(id)`, then `reindex(id)`.
   - `chat.delete`: `shelf.delete(id)`, then `halt(id)`, so a reply being written stops and nothing saved for after is sent.
   - `chat.purge`: refused with NOT_DELETED unless `shelf.state(id).deleted_at` is set, also for a temporary chat whose time is up; then `shelf.purge(id)`.
   - `chat.sweep`: `{"gone": shelf.sweep()}`.
   The others answer `{"thread_id": id}`.
3. A `ShelfError` becomes an `EndpointError` with the same words.
4. After each change, `audit.emit({"event": "owner_command", "command": <the op>, "thread": id})`; for the sweep, `{"event": "chat.gone", "thread": id}` for each. Never a title or a word of the chat.

## Tests
Create tests/aiplatform/test_cl4_shelf_ops.py. Make `store = WorkStore(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False), clock)`, where `clock` returns a time the test can move, a real `ChatShelf`, lists that record `halt` and `reindex`, and `AuditList` from `aiplatform.pipeline_engine.standin`.
- Each op does its one thing, answers the id, and leaves exactly one audit event without the title in it.
- A rename with newlines and double spaces is one line; 200 characters become TITLE_CHARS; "  " is refused with NO_TITLE and changes nothing.
- `chat.pin` with "false" or without "pinned" is refused.
- Another lead's thread and an unknown one are refused by all six, in the same words. A deleted chat is refused by rename, pin, archive and delete, and accepted by put_back and purge.
- Delete halts after the chat is marked: a `halt` that looks sees it deleted. Deleting a case is refused with NOT_A_CHAT, and nothing is halted.
- Purge of a chat that isn't deleted, of an archived one, and of a temporary one older than 24 hours is refused with NOT_DELETED; after delete it works once, and then the chat isn't in the list.
- The sweep answers the ids that are gone and leaves one event for each; with nothing due it answers `[]` and leaves none.

## Read only these
- `cat src/aiplatform/pipeline_engine/chat_shelf.py`
- `sed -n '1,45p;/^class MemoryOpError/,/^def open_memory/p;/    def ops/,/    # Views/p' src/aiplatform/pipeline_engine/memory_ops.py`
- `grep -n -A8 'class AuditSink\|class AuditList' -r src/aiplatform/pipeline_engine src/aiplatform/tool_server`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
