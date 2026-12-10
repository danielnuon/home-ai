---
id: m3-memory-forget
kind: fix
priority: 52
depends_on: [m2-memory-edit]
allowed_paths:
  - src/aiplatform/personal/memory.py
  - tests/aiplatform/test_personal_memory_forget.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_memory_forget.py tests/aiplatform/test_personal_memory_edit.py tests/aiplatform/test_personal_memory_save.py
  - ruff check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_forget.py
  - ruff format --check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_forget.py
  - mypy src/aiplatform/personal/memory.py
---
# Forget memory items, with Undo for ten minutes

## Goal
In `src/aiplatform/personal/memory.py` (spec 15.9.7), `forget` and `restore` still have the
body `_not_written()`. Implement them exactly as their docstrings say, then delete
`_not_written` and the `NoReturn` import (nothing uses them by then), and test them in a new
file `tests/aiplatform/test_personal_memory_forget.py`.

## How to work
- Read only `memory.py` (constants, `_event`, `get`, `save`, `forget`, `restore`). Do not open
  the other memory test files.
- Add `import datetime as dt`; compare times with `dt.datetime.fromisoformat`.
- Give each method you write a `Raises:` section in place of its "Refusals" line.
- Copy the `store()` and `save()` helpers from the top of
  `tests/aiplatform/test_personal_memory_save.py` (the first 20 lines only). For restore
  timing, build the store with your own clock instead:
  `now = ["2026-12-10T08:00:00+00:00"]`, `MemoryStore(conn, clock=lambda: now[0])`, and set
  `now[0]` between calls.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 9):
1. `forget` deletes the row and returns it with `forgotten_at`; `get(id)` is None.
2. The `"forget"` event has `before_sha256` = the text's hash and `after_sha256` NULL, and no
   `memory_events` row anywhere contains the text (check every column of every row).
3. `forget` on an unknown id raises `GONE_REASON`.
4. Forgetting an item that another item supersedes (set `supersedes_id` on a second item with
   SQL, with `PRAGMA foreign_keys = ON`) works, and the second item's `supersedes_id` is NULL.
5. `restore` 9 minutes 59 seconds after puts the row back with every original column equal and
   adds a `"save"` event.
6. `restore` at exactly 10 minutes and at 11 minutes raises
   `"Too late to undo: that note is gone."` (parametrize).
7. `restore` twice raises `"That note is already back."` the second time.
8. `restore` of a row whose `forgotten_at` has a different offset
   (`"2026-12-10T00:00:00-08:00"`, which is 08:00 UTC) with the clock at
   `"2026-12-10T08:05:00+00:00"` works.
9. After forget then restore, `items()` lists the item again.

## Edge cases (spec 8.9.6 rule 2)
- `dates-and-times.md`: D12 (tests 5-6: just before, exactly at, after the 10-minute limit),
  D5/D10 (test 8: offsets compare as instants). D1-D4, D6-D9, D11 concern calendars.
- `files-and-state.md`: F2 does not apply (no files); C3 from `collections.md` (test 7).

## Do not
Change any other method, any other file, or any signature.

## Done when
Every command under `checks` passes.
