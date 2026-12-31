---
id: af3-file-box
kind: feature
risk: R2
priority: 14
steps: 60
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
Write the bodies of the eight methods of `FileBox` exactly as their docstrings say.
- Each holds `self.store.lock` for its whole length. SQL uses `?`. Unsent is `thread_id IS NULL`.
- Several statements are one unit: a private context manager that runs `SAVEPOINT files`, then `RELEASE files`; on an exception `ROLLBACK TO files`, `RELEASE files`, `raise`.
- `add`: old unsent files go first (`added <= now - UNSENT_HOURS`, ISO times of `self.store.clock()`), then the count, then the rows; pages count from 1. The id is `"F-" + secrets.token_hex(8)`.
- `attach`: `UPDATE chat_files SET thread_id = ? WHERE id = ? AND thread_id IS NULL`, and a row in `chat_file_turns` with `place` from 0.
- `carry`: `INSERT INTO chat_file_turns SELECT ?, place, file_id FROM chat_file_turns WHERE turn_id = ?`.
- `of_turns`: 500 ids at a time. Only `data` reads the column `data`.

## Tests
Create tests/aiplatform/test_af3_file_box.py. Make `store = WorkStore(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False), clock)` with a clock the test can move, chats with `store.open_thread("atlas", "Test")`, a session with `store.lead_session(chat, "full", "web")`, turns with `store.add_turn(session, None, "owner", "text")`.
- Add two files, attach them, read them back with `of_turns`, `text` and `data`.
- `attach` with a second id that is unknown raises FileBoxError(GONE), and the first is still unsent.

## Read only these
- `cat src/aiplatform/pipeline_engine/file_box.py`
- `sed -n '/^class WorkStore/,/    def threads/p;/    def add_turn/,/    def update_turn/p' src/aiplatform/pipeline_engine/store.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names stay as they are unless a step names them; test_factory_contracts.py pins them. When no stub is left, delete `_not_written` and its import, say "The docstrings" in place of "Queue task ... writes the bodies; the docstrings", and drop unneeded `# noqa: DOC502`. Change a file with a short python3 script, never by writing it again. No network, no new packages, only made-up values. Never put a file's words or name in an error or a log. An independent reviewer reads every line.

## Done when
All checks pass.
