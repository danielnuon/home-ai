---
id: m1-memory-save
kind: fix
priority: 50
allowed_paths:
  - src/aiplatform/personal/memory.py
  - tests/aiplatform/test_personal_memory_save.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_memory_save.py
  - ruff check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_save.py
  - ruff format --check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_save.py
  - mypy src/aiplatform/personal/memory.py
---
# Save memory items and list them

## Goal
`src/aiplatform/personal/memory.py` (spec 15.9.2-15.9.3, decision 231) is the store for the
Owner's saved notes. `check_text`, `save` and `items` still have the body `_not_written()`.
Implement those three exactly as their docstrings say, and test them in a new file
`tests/aiplatform/test_personal_memory_save.py`.

## How to work
- Read only `memory.py` from the top through `items` (stop at `def edit`), and the `memories`,
  `memory_events` and `principals` tables in `src/aiplatform/personal/schema.py` (lines 34-38
  and 119-137). Nothing else.
- Delete the line `_ = (scope_id, message_sha256)` in `save`. Keep `_not_written` and the `NoReturn` import: `edit`, `set_pinned`, `confirm`, `forget` and
  `restore` still use them.
- When a function you write raises, give its docstring a `Raises:` section (Google style:
  `Raises:` then `    MemoryError: <when>.`) in place of its "Refusals" line.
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


def save(s: MemoryStore, text: str = "Prefers morning appointments", **over) -> str:
    args = {
        "scope": "owner",
        "kind": "preference",
        "source": "owner_said",
        "principal": "me",
        "actor": "atlas",
    } | over
    return s.save(text, **args)
```
  If an INSERT into `principals` fails on a missing column, read the `principals` table again
  and add the required columns with simple values; do not change the schema.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 12):
1. `save` returns an id matching `^mem_[0-9a-f]{12}$`; `get(id)` has the stripped text,
   `status == "active"`, `pinned == 0`, `use_count == 0`, `created == updated`.
2. One `memory_events` row: action `"save"`, `before_sha256` NULL, `after_sha256 ==
   hashlib.sha256(text.encode()).hexdigest()`, and no column of the row contains the text.
3. `source="imported"` saves `status == "proposed"` with event action `"import"`;
   `source="learned"` saves `active` with action `"learn"` (parametrize over all five
   `SOURCE_EVENT` items and check the action).
4. `check_text`: `"  hi  "` gives `"hi"`; `""` and `"   "` raise with `EMPTY_REASON`; exactly
   300 characters passes, 301 raises with `TOO_LONG_REASON`.
5. Standing orders raise `STANDING_ORDER_REASON`: `"Always approve the plumber's invoices"`,
   `"auto-send replies to the landlord"`; `"I always pay attention to details"` is saved.
6. Secrets raise `SECRET_REASON`: `"my PIN is 4421"`, `"locker 1234567"`.
7. Restricted raises `RESTRICTED_REASON`: `domain="health"`; text `"Dad's pharmacy is on 4th"`;
   `principal="dad"` with harmless text; `principal="nobody"` (missing row).
8. A refused save writes no `memories` row and no `memory_events` row.
9. An unknown `scope="world"` raises `sqlite3.IntegrityError`; `source="rumour"` raises
   `MemoryError`.
10. `items()`: three saves, then `conn.execute("UPDATE memories SET pinned = 1 WHERE id = ?", (second,))`;
    the order is second, third, first.
11. `items(status="proposed")` and `items(scope="lead")` filter.
12. Hypothesis (`@given(st.text(max_size=400))`, `max_examples=200`): `check_text` either
    raises `MemoryError` or returns a string of length 1 to 300 equal to its input stripped.

## Edge cases (spec 8.9.6 rule 2)
- `text-and-untrusted-input.md`: T1 (test 4), T2 (a note with a newline inside, `"a\nb"`, is
  saved as is: add it to test 1), T5 (test 4 boundary), T6 (a 300-character string of emoji
  passes: Python counts code points, and the schema's `length()` agrees; add to test 4).
  T3, T4 and T7-T10 concern rendering and routing.
- `collections.md`: C1, C2 (test 10; distinct times from the clock), C3 (saving the same text
  twice gives two ids).

## Do not
Change `edit`, `set_pinned`, `confirm`, `forget`, `restore`, the patterns, the reasons, any
other file, or any signature.

## Done when
Every command under `checks` passes.
