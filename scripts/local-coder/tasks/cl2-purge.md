---
id: cl2-purge
kind: feature
risk: R2
priority: 14
steps: 80
minutes: 40
data_class: public
depends_on: [cl1-shelf-store]
allowed_paths:
  - src/aiplatform/pipeline_engine/chat_shelf.py
  - tests/aiplatform/test_cl2_purge.py
checks:
  - python -m pytest -q tests/aiplatform/test_cl2_purge.py tests/aiplatform/test_cl1_shelf_store.py
  - ruff check src/aiplatform/pipeline_engine/chat_shelf.py tests/aiplatform/test_cl2_purge.py
  - ruff format --check src/aiplatform/pipeline_engine/chat_shelf.py tests/aiplatform/test_cl2_purge.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/chat_shelf.py
  - pydoclint src/aiplatform/pipeline_engine/chat_shelf.py
---
# Chat list: delete a chat for good, once its time is up

## Goal
In src/aiplatform/pipeline_engine/chat_shelf.py write the bodies of `gone_at`, `due`, `purge` and `sweep` exactly as their docstrings say. This is the only code that destroys a chat, so nothing beyond the one chat may ever change.
1. `gone_at`: times from `datetime.fromisoformat`; `created` for a temporary chat, `deleted_at` from `self.state`. `due`: `gone_at` is not None and is at or before `self.store.clock()`.
2. Add `def _check(self, thread_id: str) -> None` with the refusals of `purge`, in this order: no such thread is `KeyError(thread_id)`; a kind other than "conversation" NOT_A_CHAT; neither deleted nor `due` NOT_DELETED; `self.busy(thread_id)` WRITING.
3. `purge`: `self._check(thread_id)`; then `self.unindex(thread_id)`, with no lock held; then under `self.store.lock`, `self._check(thread_id)` again and one transaction, `BEGIN IMMEDIATE` to `COMMIT`, with `ROLLBACK` and `raise` on any exception. Its statements, in this order, each `WHERE` on this thread id alone:
   - `DELETE FROM thread_summaries`, `DELETE FROM turns`, `DELETE FROM thread_events`, `DELETE FROM sessions`, by `thread_id`
   - `UPDATE threads SET parent_thread = NULL` by `parent_thread`; `UPDATE routes`, `UPDATE ideas` and `UPDATE tasks`, `SET thread_id = NULL` by `thread_id`
   - `DELETE FROM threads` by `id`; its rows in `chat_shelf` and `later_messages` go with it.
   After the transaction, `PRAGMA wal_checkpoint(TRUNCATE)`, so the words don't linger in the write-ahead file.
4. `sweep`: for every thread of `self.store.threads()` that is `due`, `purge` it; a ShelfError or KeyError skips that one and goes on. Anything else is raised.
5. These are the last stubs: delete `_not_written`, the NoReturn import and the `# noqa: DOC502` marks that are no longer needed, and in the module docstring change "Queue tasks cl1 and cl2 write the bodies; the docstrings" to "The docstrings".

## Tests
Create tests/aiplatform/test_cl2_purge.py. Make `store = WorkStore(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False), clock)`, where `clock` returns a time the test can move, `LaterBox(store.conn, store.lock, store.clock)`, and a helper that opens a chat with two sessions, an edited message (so two turns share a parent), a tool turn, a summary, an event and a saved message, each with a word of its own such as "word-a".
- Two such chats; delete and purge one: every table's rows of the other are byte for byte the same as before, and the purged chat's word is found in no text column of any table (walk `sqlite_master`).
- Fail-safe for tables added later: for every table, `PRAGMA foreign_key_list` that points to `threads`, `turns` or `sessions` is in a list written in the test; the message tells the reader to handle the new table in `purge`. After a purge `PRAGMA foreign_key_check` is empty.
- With a file database and WAL on, the word is in neither the database file's bytes nor the `-wal` file's.
- A chat branched from it stays with `parent_thread` None. A row of `routes`, `ideas` and `tasks` that named it stays with `thread_id` None.
- Refused with the exact words, nothing changed and nothing unindexed: not deleted, an archived one, a case, busy. Unknown: KeyError. A `busy` that is False the first time and True the second is refused by the check in the transaction, with nothing deleted.
- A trigger that raises on `DELETE ON threads` leaves the whole chat as it was, and the store still works.
- `unindex` runs before anything is deleted and with the lock free (a second thread can take it).
- `due`: 29 days 23 hours after deleting is False, exactly 30 days is True. A temporary chat: 23:59 False, 24:00 True, counted from when it was made and not from its last message. Kept (`set_thread(id, temporary=0)`): never. Deleted after an hour: gone at 24 hours, the earlier one. An old chat that is only archived: never.
- `sweep` returns only the ids that are gone, skips a busy one and goes on to the next, and takes the busy one the next time.

## Read only these
- `cat src/aiplatform/pipeline_engine/chat_shelf.py`
- `sed -n '/^_V1_THREADS/,/^_V1_LIVE/p;/^_V2_FRONT_DOOR/,/^\"\"\"$/p' src/aiplatform/task_store/schema.py`
- `sed -n '/^CREATE TABLE ideas/,/^);/p;/^CREATE TABLE tasks/,/^);/p' src/aiplatform/task_store/schema.py`
- `sed -n '/    def add_turn/,/    def recover/p' src/aiplatform/pipeline_engine/store.py`
- `sed -n '1,60p' src/aiplatform/pipeline_engine/later.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
