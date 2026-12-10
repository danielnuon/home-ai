---
id: m1b-memory-save
kind: fix
priority: 51
depends_on: [m1a-memory-check-items]
allowed_paths:
  - src/aiplatform/personal/memory.py
  - tests/aiplatform/test_personal_memory_save.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_memory_save.py
  - ruff check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_save.py
  - ruff format --check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_save.py
  - mypy src/aiplatform/personal/memory.py
---
# Save memory items

## Goal
In `src/aiplatform/personal/memory.py` (spec 15.9.2-15.9.3), `save` still has the body
`_not_written()`. Implement it exactly as its docstring says (it calls `check_text`, already
written), and test it in a new file `tests/aiplatform/test_personal_memory_save.py`. (Split from
m1, whose prompt outgrew the context.)

## How to work
- Read only lines 1-195 of `memory.py` (constants, `_event`, `get`, `save`). Nothing else.
- Delete the line `_ = (scope_id, message_sha256)` in `save`.
- The principal check: `row = self.conn.execute("SELECT relationship FROM principals WHERE id = ?", (principal,)).fetchone()`;
  restricted when `row is None or row["relationship"] != "self"`.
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

## Do
Tests (about 7):
1. `save` returns an id matching `^mem_[0-9a-f]{12}$`; `get(id)` has the stripped text,
   `status == "active"`, `pinned == 0`, `created == updated`.
2. One `memory_events` row: action `"save"`, `before_sha256` NULL, `after_sha256` equal to
   `hashlib.sha256(text.encode()).hexdigest()`, and no column of the row contains the text.
3. Parametrize over the five `SOURCE_EVENT` items: the event action matches; `"imported"` saves
   `status == "proposed"`, the rest `"active"`.
4. Restricted raises `RESTRICTED_REASON`: `domain="health"`; text `"Dad's pharmacy is on 4th"`;
   `principal="dad"`; `principal="nobody"`.
5. A refused save (restricted, or a standing order) writes no `memories` and no
   `memory_events` row.
6. `scope="world"` raises `sqlite3.IntegrityError`; `source="rumour"` raises `MemoryError`.
7. Saving the same text twice gives two different ids.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C3 (test 7). Text cases were covered by m1a.

## Do not
Change any other method, any other file, or any signature.

## Done when
Every command under `checks` passes.
