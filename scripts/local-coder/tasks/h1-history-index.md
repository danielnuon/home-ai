---
id: h1-history-index
kind: fix
priority: 53
allowed_paths:
  - src/aiplatform/history/index.py
  - tests/aiplatform/test_history_index.py
checks:
  - python -m pytest -q tests/aiplatform/test_history_index.py
  - ruff check src/aiplatform/history/index.py tests/aiplatform/test_history_index.py
  - ruff format --check src/aiplatform/history/index.py tests/aiplatform/test_history_index.py
  - mypy src/aiplatform/history/index.py
---
# Index past threads for search

## Goal
`src/aiplatform/history/index.py` (spec 15.9.4, decision 231) is the keyword index of past
conversations. `index_thread` and `remove` still have the body `_not_written()`. Implement them
exactly as their docstrings say, and test them and `fts_query` in a new file
`tests/aiplatform/test_history_index.py`.

## How to work
- Read only `index.py`. Nothing else.
- Keep `_not_written` and `NoReturn`: `search` still uses them.
- The connection is in autocommit mode; wrap the replace in `with self.conn:` only if the
  connection is not autocommit, otherwise use explicit `BEGIN` and `COMMIT`
  (`self.conn.execute("BEGIN")` ... `COMMIT`, with `ROLLBACK` on an exception).
- Upsert with `INSERT INTO threads (...) VALUES (...) ON CONFLICT(id) DO UPDATE SET ...`.
- Test helpers, verbatim:

```python
import sqlite3
from aiplatform.history.index import HistoryIndex, fts_query


def index() -> HistoryIndex:
    return HistoryIndex(sqlite3.connect(":memory:", isolation_level=None))


def thread(tid: str = "TH-1", **over) -> dict:
    return {
        "id": tid,
        "title": "Book an oil change",
        "lead": "custodian",
        "state": "resolved",
        "created": "2026-10-03T09:00:00+00:00",
        "last_activity": "2026-10-03T10:00:00+00:00",
        "temporary": False,
        "data_class": "internal",
        "outcome": "done",
        "summary": "Booked for Tuesday at 9.",
    } | over


TURNS = [
    {"id": "u1", "author": "owner", "text": "Book an oil change"},
    {"id": "u2", "author": "lead", "text": "Booked for Tuesday."},
    {"id": "u3", "author": "tool", "text": "calendar.create ok"},
    {"id": "u4", "author": "owner", "text": "   "},
]


def entries(ix: HistoryIndex, tid: str = "TH-1") -> list[tuple]:
    return ix.conn.execute(
        "SELECT turn_id, author, text FROM entries WHERE thread_id = ? ORDER BY turn_id", (tid,)
    ).fetchall()
```
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 10):
1. `index_thread(thread(), TURNS)` returns 3 and indexes `u1`, `u2` and `summary` (not the tool
   turn, not the blank one).
2. The `threads` row has the title, lead, state, dates and `closing_summary`.
3. Indexing again with only `[TURNS[0]]` returns 2 (u1 and summary): the old rows are gone.
4. `summary=None` and `summary=""` add no summary row.
5. `temporary=True` returns 0 and leaves no `threads` or `entries` row, also when the thread
   was indexed before; `data_class="restricted"` the same.
6. Title `None` and `""` store the id as title.
7. `remove("TH-1")` drops both tables' rows; `remove("nope")` raises nothing.
8. Two threads are independent: indexing or removing one leaves the other's rows.
9. `fts_query`: `"oil change"` gives `'"oil" "change"'`; `'a"b'` gives `'"a""b"'`; `"  "`,
   `"!!"` and `'"'` give None; 20 words keep 12; the result used in
   `SELECT count(*) FROM entries WHERE entries MATCH ?` never raises
   `sqlite3.OperationalError`.
10. Hypothesis (`@given(st.text(max_size=80))`, `max_examples=200`): for any text, `fts_query`
    gives None or an expression that `MATCH` accepts on an indexed table (no
    `sqlite3.OperationalError`).

## Edge cases (spec 8.9.6 rule 2)
- `text-and-untrusted-input.md`: T1 (tests 1, 6, 9), T3 (FTS5 operators and quotes in test 9
  and 10 are the query-language version of T3), T6 (add `"café"` to the index and check
  `fts_query("cafe")` matches it: `remove_diacritics`). T4, T5, T7-T10 concern Discord, length
  and routing.
- `collections.md`: C1 (tests 1, 3), C3 (test 3: re-indexing replaces, never duplicates).

## Do not
Change `search`, `fts_query`, `SCHEMA`, any other file, or any signature.

## Done when
Every command under `checks` passes.
