---
id: h2b-history-search-tests
kind: tests
priority: 55
depends_on: [h2a-history-search]
allowed_paths:
  - tests/aiplatform/test_history_search_more.py
checks:
  - python -m pytest -q tests/aiplatform/test_history_search_more.py
  - ruff check tests/aiplatform/test_history_search_more.py
  - ruff format --check tests/aiplatform/test_history_search_more.py
---
# More tests for searching past threads

## Goal
`search` in `src/aiplatform/history/index.py` works and has four tests. Add the rest in a new
file `tests/aiplatform/test_history_search_more.py`. Do not change the module. (Split from h2.)

## How to work
- Read only lines 130-200 of `index.py` (`search`). Do not open any test file.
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
Tests (about 6):
1. Ranking: a thread whose one message is `"oil oil oil change"` ranks before one whose message
   mentions oil once among 40 other words.
2. Ties: two threads with identical turns rank the newer `last_activity` first.
3. `since="2026-10-03"` keeps a thread active `2026-10-03T23:59:00+00:00` and drops one active
   `2026-10-02T23:59:00+00:00`; `until="2026-10-03T00:00:00+00:00"` keeps the first.
4. `limit=1` gives one hit; `limit=0` gives one; with 12 matching threads `limit=50` gives 10.
5. A thread with five matching messages has three excerpts.
6. Queries with FTS5 syntax (`'oil NEAR(change)'`, `'title:oil'`, `'"oil'`) never raise.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C2 (test 2), C4 (test 4). `dates-and-times.md`: D10, D12 (test 3).
  `text-and-untrusted-input.md`: T3 (test 6).

## Do not
Change any file except the new test file.

## Done when
Every command under `checks` passes.
