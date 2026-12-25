---
id: cl6-shelf-wiring
kind: feature
risk: R2
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [cl5-shelf-list]
allowed_paths:
  - src/aiplatform/pipeline_engine/standin.py
  - src/aiplatform/pipeline_engine/tools.py
  - tests/control_center/test_cl6_shelf_wiring.py
checks:
  - python -m pytest -q tests/control_center/test_cl6_shelf_wiring.py tests/control_center/test_engine_chat.py tests/aiplatform/test_engine_memory_ops.py
  - ruff check src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/tools.py tests/control_center/test_cl6_shelf_wiring.py
  - ruff format --check src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/tools.py tests/control_center/test_cl6_shelf_wiring.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/tools.py
  - pydoclint src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/tools.py
---
# Chat list: switch it on in the engine

## Goal
1. src/aiplatform/pipeline_engine/tools.py, class `PlatformTools`: `__init__` ends with `self.away: Callable[[], Container[str]] = frozenset`, with the comment "Archived and deleted chats (decision 272); set where the engine is put together." `_work_status` reads it once and leaves those threads out of its counts and its list.
2. src/aiplatform/pipeline_engine/standin.py, `assemble`: keep the `PlatformTools` in a variable, and after `memory` is made:
   - `shelf = ChatShelf(store, loop.busy, memory.unindex)`
   - `memory.hidden = lambda thread_id: shelf.state(thread_id).deleted_at is not None`
   - `platform_tools.away = shelf.away`
   - `endpoints.shelf = shelf`
   - `endpoints.serve(ShelfOps(shelf, loop.halt, memory.reindex, audit).ops())`
Change nothing else in `assemble`.

## Tests
Create tests/control_center/test_cl6_shelf_wiring.py. Drive Brain through `engine_client` from `tests.control_center.test_engine_chat`.
- `GET /api/v1/chat/atlas` has `put_away` with two empty lists and `keep_days` 30.
- Send a message and wait for the reply (with a deadline, never a fixed sleep). PUT `.../pinned`, PUT `.../title`, POST `.../archive`, `.../put-back`, `.../delete`, `.../put-back`, `.../delete`, `.../purge` under `/api/v1/chat/atlas/<thread>`: after each, the answer has the chat where it belongs and with its new name.
- A word of the message is found by the past-chat search before deleting, not after it, and again after putting back.
- A deleted chat's address answers 404; purging a chat that isn't deleted answers 409 and it is still there.
- Deleting while a reply is being written (a model that waits on an Event): the chat is in "deleted", the word isn't in the search once the reply has ended, and nothing hangs. Give this test a deadline of 10 seconds, as a deadlock is what it looks for.
- `work.status`, called as a lead, names neither an archived nor a deleted chat.

## Read only these
- `sed -n '/^def assemble/,/^def build_standin/p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n '/^class PlatformTools/,/    def register/p;/    def _work_status/,/    def _cost/p' src/aiplatform/pipeline_engine/tools.py`
- `sed -n '1,75p' tests/control_center/test_engine_chat.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
