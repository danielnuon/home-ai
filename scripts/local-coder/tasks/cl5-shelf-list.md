---
id: cl5-shelf-list
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [sa3-later-ops, cl4-shelf-ops]
allowed_paths:
  - src/aiplatform/pipeline_engine/endpoints.py
  - tests/aiplatform/test_cl5_shelf_list.py
checks:
  - python -m pytest -q tests/aiplatform/test_cl5_shelf_list.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/endpoints.py tests/aiplatform/test_cl5_shelf_list.py
  - ruff format --check src/aiplatform/pipeline_engine/endpoints.py tests/aiplatform/test_cl5_shelf_list.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/endpoints.py
  - pydoclint src/aiplatform/pipeline_engine/endpoints.py
---
# Chat list: archived and deleted chats leave the list

## Goal
In src/aiplatform/pipeline_engine/endpoints.py, class `ChatEndpoints`:
1. `__init__` ends with `self.shelf: ChatShelf | None = None`, with the comment "Where chats stand (decision 272); set where the engine is put together." While it is None everything answers as it does today.
2. Add `def _deleted(self, thread_id: str) -> bool`, "Whether the Owner deleted this chat; no lead and no page can open it then."
3. `_lead_thread` and `_owned_thread` treat a deleted chat like one that isn't there, with the words they have.
4. `thread_view` answers one more key, `"pinned"`: the shelf's `state(id).pinned`, False without a shelf.
5. `_threads`: with a shelf, `away = self.shelf.away()`. `"threads"` leaves out every chat in `away`. `"put_away"` is `{"archived": [...], "deleted": [...], "keep_days": KEEP_DAYS}`: views of this lead's chats, the last put away first; one that is both is only in "deleted". A view in "deleted" has one more key, `"gone_at"`: `self.shelf.gone_at(thread)` as ISO text. A chat that is `due` is in none of the three lists: it is only waiting for the sweep. Without a shelf there is no `"put_away"` key.
6. `_board` leaves out every chat in `away` too.
7. `_send` to an archived chat puts it back on the list (`self.shelf.put_back`) before `self.loop.submit`.

## Tests
Create tests/aiplatform/test_cl5_shelf_list.py. Make an engine `e` as `engine()` in tests/aiplatform/test_front_door.py does, with a clock the test can move, and set `e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)`; for "without a shelf" set it to None.
- Without a shelf: no "put_away" key, `pinned` False.
- Archived, deleted, and both: each chat is in exactly the list named above, in order; `gone_at` is 30 days after deleting, and 24 hours after it was made for a temporary chat deleted at once. Another lead's chats are in none.
- A chat that is due, deleted or temporary, is in no list.
- `chat.thread`, `chat.send`, `chat.edit`, `chat.regenerate`, `chat.branch`, `chat.stop`, `chat.set`, `work.resolve` and `work.move` are refused for a deleted chat and change nothing. `chat.thread` opens an archived one.
- A message to an archived chat puts it back and is answered; its pin is still there.
- `work.board` has neither.

## Read only these
- `sed -n '/^class ChatEndpoints/,/    def serve/p;/    # Views/,/    def turn_view/p;/    def _threads(/,/    def _command/p;/    def _send(/,/    def _edit/p' src/aiplatform/pipeline_engine/endpoints.py`
- `sed -n '1,75p;/    def gone_at/,/    def purge/p' src/aiplatform/pipeline_engine/chat_shelf.py`
- `sed -n '25,95p' tests/aiplatform/test_front_door.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
