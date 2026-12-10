---
id: m1a-memory-check-items
kind: fix
priority: 50
allowed_paths:
  - src/aiplatform/personal/memory.py
  - tests/aiplatform/test_personal_memory_items.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_memory_items.py
  - ruff check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_items.py
  - ruff format --check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_items.py
  - mypy src/aiplatform/personal/memory.py
---
# Check note text and list memory items

## Goal
In `src/aiplatform/personal/memory.py` (spec 15.9.2), `check_text` and `items` still have the
body `_not_written()`. Implement both exactly as their docstrings say, and test them in a new
file `tests/aiplatform/test_personal_memory_items.py`. (Split from m1, whose prompt outgrew the
context: read only the lines named below.)

## How to work
- Read only lines 1-100 (constants and patterns) and 195-224 (`check_text`, `items`) of
  `memory.py`. Nothing else.
- `check_text` body: strip; then the four checks in the docstring's order, each
  `raise MemoryError(<REASON>)`; return the stripped text.
- `items` body: one `SELECT * FROM memories` with optional `WHERE status = ?` / `scope = ?`
  (build the clauses and parameters in lists), `ORDER BY pinned DESC, updated DESC, id`; return
  `[dict(r) for r in rows]`.
- Keep `_not_written` and the `NoReturn` import: other methods still use them.
- When a function you write raises, give its docstring a `Raises:` section (`Raises:` then
  `    MemoryError: <when>.`) in place of its "Refusals" line.
- Keep each test short. Run only the new test file. Do not print whole files: use
  `sed -n 'A,Bp'` for line ranges.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

- Test setup, verbatim:

```python
import sqlite3
import pytest
from aiplatform.personal.store import migrate
from aiplatform.personal.memory import MemoryError, MemoryStore


def store() -> MemoryStore:
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('me', 'Danny', 'self')"
    )
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('dad', 'Dad', 'parent')"
    )
    times = iter(f"2026-12-10T08:{m:02d}:00+00:00" for m in range(60))
    return MemoryStore(conn, clock=lambda: next(times))
```
  If an INSERT into `principals` fails on a missing column, read the `principals` table again
  and add the required columns with simple values; do not change the schema.
- `save` is not written yet, so insert rows for `items` tests with SQL:
  `s.conn.execute("INSERT INTO memories (id, scope, principal, kind, text, source, status, pinned, created, updated) VALUES (?, ?, 'me', 'fact', ?, 'owner_said', ?, ?, ?, ?)", (id_, scope, text, status, pinned, t, t))`.
  Write a `row(s, id_, *, scope="owner", status="active", pinned=0, t="2026-12-10T08:00:00+00:00")` helper instead.

## Do
Tests (about 6):
1. `check_text("  hi  ") == "hi"`; `""` and `"   "` raise with `EMPTY_REASON`.
2. Exactly 300 characters passes; 301 raises `TOO_LONG_REASON`; 300 emoji pass.
3. `"Always approve the plumber's invoices"` and `"auto-send replies"` raise
   `STANDING_ORDER_REASON`; `"I always pay attention"` passes.
4. `"my PIN is 4421"` and `"locker 1234567"` raise `SECRET_REASON`.
5. `items()`: rows a (t 08:00), b (08:01, pinned), c (08:02) come back b, c, a; two rows with the
   same `updated` come back by id. `items(status="proposed")` and `items(scope="lead")` filter.
6. Hypothesis (`@given(st.text(max_size=400))`, `max_examples=200`): `check_text` either raises
   `MemoryError` or returns its input stripped, 1 to 300 characters long.

## Edge cases (spec 8.9.6 rule 2)
- `text-and-untrusted-input.md`: T1, T5, T6 (tests 1, 2). `collections.md`: C1, C2 (test 5).

## Do not
Change `save`, `edit`, `set_pinned`, `confirm`, `forget`, `restore`, any other file, or any
signature.

## Done when
Every command under `checks` passes.
