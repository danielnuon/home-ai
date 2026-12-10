---
id: bi2-brief-threads
kind: fix
priority: 41
depends_on: [bi1-brief-approvals]
allowed_paths:
  - src/aiplatform/personal/brief_inputs.py
  - tests/aiplatform/test_personal_brief_threads.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_brief_threads.py tests/aiplatform/test_personal_brief_inputs.py
  - ruff check src/aiplatform/personal/brief_inputs.py tests/aiplatform/test_personal_brief_threads.py
  - ruff format --check src/aiplatform/personal/brief_inputs.py tests/aiplatform/test_personal_brief_threads.py
  - mypy src/aiplatform/personal/brief_inputs.py
---
# List blocked threads and threads that need the Owner in the daily brief

## Goal
`thread_items` in `src/aiplatform/personal/brief_inputs.py` (spec 15.8.9, decision 231) still
has the body `_not_written()`. Implement it exactly as its docstring says, with one
SQL query, then delete `_not_written` and the `NoReturn` import (nothing uses them by then), and test it and `gather` in a new file `tests/aiplatform/test_personal_brief_threads.py`.

## How to work
- Read only `thread_items`, `OWNER_STATES`, `STATE_WORDS`, `Sources`, `gather`, `_threads` and
  `GATE_DOWN`/`TASKS_DOWN` in `brief_inputs.py`, and `Item` in `src/aiplatform/personal/brief.py`
  (lines 26-40). Do not open `test_personal_brief_inputs.py`.
- Query: `SELECT id, title, state, blocked_code, last_activity FROM threads WHERE state IN
  ('blocked', 'needs_owner') AND temporary = 0`. Sort in Python by
  `(OWNER_STATES.index(state), last_activity)`. Read columns by name (`row["id"]`), and set
  `conn.row_factory = sqlite3.Row` is the caller's job, so in tests set it yourself.
- Build the test database with this helper, verbatim:

```python
import sqlite3
from aiplatform.task_store.store import migrate


def db(*rows: tuple[str, str | None, str, str | None, str, int]) -> sqlite3.Connection:
    """rows: (id, title, state, blocked_code, last_activity, temporary)."""
    conn = sqlite3.connect(":memory:")
    migrate(conn)
    for tid, title, state, code, last, temp in rows:
        conn.execute(
            "INSERT INTO threads (id, kind, lead, data_class, created, last_activity, state,"
            " blocked_code, title, temporary) VALUES (?, 'conversation', 'atlas', 'internal',"
            " ?, ?, ?, ?, ?, ?)",
            (tid, last, last, state, code, title, temp),
        )
    conn.row_factory = sqlite3.Row
    return conn
```
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests for `thread_items` (about 6):
1. Empty table gives `()`.
2. `("TH-1", "Pay rent", "needs_owner", None, "2026-12-09T10:00:00+00:00", 0)` gives
   `(Item("Pay rent · needs you", "2026-12-09T10:00:00+00:00", "TH-1", ""),)`.
3. `("TH-2", "Fix CI", "blocked", "rework_limit", ...)` gives title `"Fix CI · blocked (rework limit)"`.
4. Title None and title `""` both use the id: `"TH-3 · needs you"` (parametrize).
5. States `working`, `idle`, `waiting`, `paused`, `review_ready` are left out, and a
   `needs_owner` row with `temporary=1` is left out.
6. Order: blocked rows first, then needs_owner; within each, oldest `last_activity` first. Use
   two of each with out-of-order inserts and assert the four refs in order.

Tests for `gather` (about 4), with `today = datetime.date(2026, 12, 10)`:
7. `Sources(gate=None, tasks_db=None)` gives `Inputs(today)` with empty approvals and threads and
   `away=False`.
8. A fake gate `lambda op: {"pending": [], "settings": {"away_mode": "on"}}[op]` gives
   `away=True`; with `"off"` it gives `False`.
9. A gate that raises `RuntimeError("down")` gives `approvals == (GATE_DOWN,)` and `away=False`.
10. A `tasks_db` path in `tmp_path` that does not exist gives `threads == ()` and the file is
    still absent afterwards; a file written with `b"not a database"` gives
    `threads == (TASKS_DOWN,)`. For a real file: create it with `sqlite3.connect(path)`,
    `migrate`, insert one needs_owner row, commit, close, and check `gather` lists it.

## Edge cases (spec 8.9.6 rule 2)
- `files-and-state.md`: F1 (test 10, missing file not created), F2 (corrupt file), F6 (it opens
  `mode=ro`: after test 10 the file's bytes are unchanged; compare `read_bytes()` before and
  after). F3-F5 and F7-F8 concern writers and the harness.
- `collections.md`: C1 (tests 1, 2, 6), C2 (test 6 ties are not needed; distinct times).
- `text-and-untrusted-input.md`: T1 (test 4).

## Do not
Change `approval_items`, `gather`, `_threads`, `Sources`, any other file, or any docstring or
signature.

## Done when
Every command under `checks` passes.
