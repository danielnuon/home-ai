---
id: af3-file-box
kind: feature
risk: R2
priority: 14
steps: 70
minutes: 40
data_class: public
depends_on: [cl2-purge, af1-extract]
allowed_paths:
  - src/aiplatform/pipeline_engine/file_box.py
  - tests/aiplatform/test_af3_file_box.py
checks:
  - python -m pytest -q tests/aiplatform/test_af3_file_box.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/pipeline_engine/file_box.py tests/aiplatform/test_af3_file_box.py
  - ruff format --check src/aiplatform/pipeline_engine/file_box.py tests/aiplatform/test_af3_file_box.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/file_box.py
  - pydoclint src/aiplatform/pipeline_engine/file_box.py
---
# Files in chat: keep them with their chat

## Goal
In src/aiplatform/pipeline_engine/file_box.py write the bodies of `FileBox.add`, `drop`, `check`, `attach`, `carry`, `of_turns`, `text` and `data` exactly as their docstrings say.
1. Every method holds `self.store.lock` for its whole length. SQL always uses `?`. "Unsent" is `thread_id IS NULL`.
2. A change of more than one statement is one transaction: a private context manager `_all_or_nothing()` that runs `SAVEPOINT files`, then `RELEASE files`; on any exception `ROLLBACK TO files`, `RELEASE files` and `raise`. A savepoint also works when a caller has a transaction open.
3. `add`: the old unsent files go first (`added <= now - UNSENT_HOURS`, times as `self.store.clock()` in ISO form), then the count, then one row in `chat_files` and one in `chat_file_pages` for each page, numbered from 1. The id is `"F-" + secrets.token_hex(8)`.
4. `attach`: `UPDATE chat_files SET thread_id = ? WHERE id = ? AND thread_id IS NULL` and one row in `chat_file_turns` with `place` from 0.
5. `carry`: `INSERT INTO chat_file_turns SELECT ?, place, file_id FROM chat_file_turns WHERE turn_id = ?`.
6. `of_turns`: in steps of 500 ids. It never reads the column `data`; neither does anything but the method `data`.

## Tests
Create tests/aiplatform/test_af3_file_box.py. Make `store = WorkStore(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False), clock)`, where `clock` returns a time the test can move, chats with `store.open_thread("atlas", "Test")`, a session with `store.lead_session(thread, "full", "web")` and turns with `store.add_turn(session, parent, "owner", "text")`.
- Add, attach, read back: name, kind, pages, cut, size, the pages in order, the bytes; `data` with another chat's id, for an unsent file and for an unknown id is None.
- An unsent file 23:59 hours old stays, at 24:00 the next `add` deletes it with its pages; a sent one stays for ever. The 21st unsent file is refused with UNSENT_FULL and leaves nothing.
- `drop` deletes an unsent file with its pages, and changes nothing for a sent or unknown one.
- `check`: 6 ids TOO_MANY; unknown, already sent, and the same id twice GONE; 5 fine; none fine.
- `attach` with a bad third id: no file belongs to the chat and no row in `chat_file_turns`. The same inside a transaction the test opened: what the test wrote before is still there.
- `carry`: both messages have the files, in order; from a message without any nothing happens.
- `of_turns` with 1,200 ids; messages without files aren't in the answer.
- Deleting the chat with `ChatShelf(store, lambda _: False, lambda _: None)`, `delete` and `purge`: no row of its files is left in the three tables, another chat's files are unchanged, and `PRAGMA foreign_key_check` is empty.
- With a file database, a word of a dropped file isn't in the file's bytes.

## Read only these
- `cat src/aiplatform/pipeline_engine/file_box.py`
- `sed -n '/^class WorkStore/,/    def threads/p;/    def add_turn/,/    def update_turn/p' src/aiplatform/pipeline_engine/store.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them; tests/aiplatform/test_factory_contracts.py pins them and is never edited. Delete `_not_written` and its NoReturn import once no stub in the file is left, change "Queue task ... writes the bodies; the docstrings" in the module docstring to "The docstrings", and drop the `# noqa: DOC502` marks that are no longer needed. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. Never put a file's words or its name in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
All checks pass.
