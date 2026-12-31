---
id: af3t-file-box-tests
kind: test
risk: R1
priority: 14
steps: 50
minutes: 35
data_class: public
depends_on: [af3-file-box]
allowed_paths:
  - tests/aiplatform/test_af3t_file_box_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_af3t_file_box_edges.py
  - ruff check tests/aiplatform/test_af3t_file_box_edges.py
  - ruff format --check tests/aiplatform/test_af3t_file_box_edges.py
---
# Files in chat: files go with their chat

## Goal
Create tests/aiplatform/test_af3t_file_box_edges.py. Change no other file.

## Tests
Make `store = WorkStore(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False), clock)` with a clock the test can move, chats with `store.open_thread("atlas", "Test")`, a session with `store.lead_session(chat, "full", "web")`, turns with `store.add_turn(session, None, "owner", "text")`.
- `data` with another chat's id, for an unsent file and for an unknown id is None.
- An unsent file 23:59 hours old stays; at 24:00 the next `add` deletes it with its pages. A sent one stays for ever. The 21st unsent file is refused with UNSENT_FULL and leaves nothing.
- `drop` deletes an unsent file with its pages, and changes nothing for a sent or unknown one.
- `check`: 6 ids TOO_MANY; unknown, sent, and the same id twice GONE; 5 and none are fine.
- A failed `attach` inside a transaction the test opened keeps what the test wrote before.
- `carry`: both messages have the files, in order. `of_turns` with 1,200 ids works and leaves out messages without files.
- `ChatShelf(store, lambda _: False, lambda _: None)`, `delete` and `purge` a chat: no row of its files is in the three tables, another chat's files are unchanged, `PRAGMA foreign_key_check` is empty.
- In a file database, a word of a dropped file isn't in the file's bytes.

## Read only these
- `cat src/aiplatform/pipeline_engine/file_box.py`
- `sed -n '/^class WorkStore/,/    def threads/p;/    def add_turn/,/    def update_turn/p' src/aiplatform/pipeline_engine/store.py`

## Boundaries
Only the listed path. The code is right already, so every test passes as soon as it is written; if one can't, leave it out and say which. No network, no new packages, only made-up values.

## Done when
All checks pass.
