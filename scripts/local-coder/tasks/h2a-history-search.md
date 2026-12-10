---
id: h2a-history-search
kind: fix
priority: 54
depends_on: [h1-history-index]
allowed_paths:
  - src/aiplatform/history/index.py
  - tests/aiplatform/test_history_search.py
checks:
  - python -m pytest -q tests/aiplatform/test_history_search.py
  - ruff check src/aiplatform/history/index.py tests/aiplatform/test_history_search.py
  - ruff format --check src/aiplatform/history/index.py tests/aiplatform/test_history_search.py
  - mypy src/aiplatform/history/index.py
---
# Search past threads

## Goal
`search` in `src/aiplatform/history/index.py` (spec 15.9.4) still has the body
`_not_written()`. Implement it as its docstring says, delete `_not_written` and the `NoReturn`
import, and add four tests in a new file `tests/aiplatform/test_history_search.py`. (Split
from h2, whose prompt outgrew the context: write the body below, do not explore.)

## How to work
- Read only lines 130-168 of `index.py` (`search`). Nothing else; do not open any test file.
- Body, nearly verbatim (adapt names, keep the SQL):

```python
query = fts_query(words)
if query is None:
    return []
limit = max(1, min(limit, LIMIT))
best: dict[str, float] = {}
for row in self.conn.execute("SELECT thread_id, rank FROM entries WHERE entries MATCH ?", (query,)):
    tid = row["thread_id"]
    best[tid] = min(best.get(tid, row["rank"]), row["rank"])
threads = []
for tid, score in best.items():
    t = self.conn.execute("SELECT * FROM threads WHERE id = ?", (tid,)).fetchone()
    day = t["last_activity"][:10]
    if lead is not None and t["lead"] != lead:
        continue
    if since is not None and day < since[:10]:
        continue
    if until is not None and day > until[:10]:
        continue
    threads.append((score, t))
# Best score first; ties: newer last_activity first, then id.
threads.sort(key=lambda pair: pair[1]["id"])
threads.sort(key=lambda pair: pair[1]["last_activity"], reverse=True)
threads.sort(key=lambda pair: pair[0])
hits = []
for _score, t in threads[:limit]:
    excerpts = self.conn.execute(
        "SELECT turn_id, snippet(entries, 0, '[', ']', '…', ?) AS text FROM entries"
        " WHERE entries MATCH ? AND thread_id = ? ORDER BY rank LIMIT ?",
        (EXCERPT_TOKENS, query, t["id"], EXCERPTS),
    ).fetchall()
    hits.append(
        Hit(
            t["id"],
            t["title"],
            t["lead"],
            t["state"],
            t["created"],
            t["last_activity"],
            t["closing_summary"],
            tuple(Excerpt(e["turn_id"], e["text"]) for e in excerpts),
        )
    )
return hits
```
  Indent it into the method. FTS5's `bm25()` cannot be used inside an aggregate here ("unable to
  use function bm25 in the requested context"); the hidden `rank` column is the same score, so
  use `rank` as above. The docstring's "lowest bm25" means lowest `rank`.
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
Tests (4):
1. `search("oil")` after indexing `thread()` with `TURNS` finds it with its title, lead, state
   and closing summary, and an excerpt whose text contains `"[oil]"` (lower or upper case as
   stored: use `.lower()`).
2. `search("oil tuesday")` finds it; `search("oil zebra")` gives `[]`.
3. `search("")` and `search("!!")` give `[]`.
4. `lead="atlas"` keeps only atlas threads (index a second thread with `lead="atlas"`).

## Do not
Change `index_thread`, `remove`, `fts_query`, any other file, or any signature.

## Done when
Every command under `checks` passes.
