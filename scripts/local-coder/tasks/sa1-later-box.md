---
id: sa1-later-box
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [cs4-steps-as-they-run]
allowed_paths:
  - src/aiplatform/pipeline_engine/later.py
  - tests/aiplatform/test_sa1_later_box.py
checks:
  - python -m pytest -q tests/aiplatform/test_sa1_later_box.py
  - ruff check src/aiplatform/pipeline_engine/later.py tests/aiplatform/test_sa1_later_box.py
  - ruff format --check src/aiplatform/pipeline_engine/later.py tests/aiplatform/test_sa1_later_box.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/later.py
  - pydoclint src/aiplatform/pipeline_engine/later.py
---
# Chat: keep the messages saved for after

## Goal
In src/aiplatform/pipeline_engine/later.py write the bodies of `LaterBox.add`, `waiting` and `take` exactly as their docstrings say. Each holds `self.lock` for its whole read and write. Order by `rowid`; the times can be equal. SQL always uses `?` parameters. They are the last stubs: delete `_not_written`, the NoReturn import and the `# noqa: DOC502` marks that are no longer needed, and in the module docstring change "Queue task sa1 writes the bodies; the docstrings" to "The docstrings".

## Tests
Create tests/aiplatform/test_sa1_later_box.py. Make `store = WorkStore(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False))`, two threads with `store.open_thread("atlas", "Test")`, and `LaterBox(store.conn, store.lock, store.clock)`.
- Three messages added with a clock that never moves come back in the order they were added; the other thread has none.
- The text comes back unchanged, with its newlines, quotes and emoji.
- A sixth message in one thread is refused with FULL and adds nothing; the other thread still takes one.
- `take(thread)` gives the oldest and removes it; on an empty thread it is None.
- `take(thread, id)` gives that one and leaves the rest in order; a second time, an unknown id, and an id from the other thread are refused with GONE and remove nothing.
- A second LaterBox on the same connection sees the same messages.
- 20 threads calling `take(thread)` at once on 5 messages: each message is handed out exactly once.
- Deleting the thread's row from `threads` removes its messages.

## Read only these
- `cat src/aiplatform/pipeline_engine/later.py`
- `sed -n '/^class WorkStore/,/    def threads/p' src/aiplatform/pipeline_engine/store.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
