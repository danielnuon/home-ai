---
id: h2-history-search
kind: fix
priority: 54
depends_on: [h1-history-index]
allowed_paths:
  - src/aiplatform/history/index.py
  - tests/aiplatform/test_history_search.py
checks:
  - python -m pytest -q tests/aiplatform/test_history_search.py tests/aiplatform/test_history_index.py
  - ruff check src/aiplatform/history/index.py tests/aiplatform/test_history_search.py
  - ruff format --check src/aiplatform/history/index.py tests/aiplatform/test_history_search.py
  - mypy src/aiplatform/history/index.py
---
# Search past threads

## Goal
`search` in `src/aiplatform/history/index.py` (spec 15.9.4) still has the body
`_not_written()`. Implement it exactly as its docstring says, then delete `_not_written` and
the `NoReturn` import, and test it in a new file `tests/aiplatform/test_history_search.py`.

## How to work
- Read only `index.py`. Do not open `test_history_index.py`; copy its first 25 lines (the
  helpers) into the new file instead.
- Two queries are simplest: one that ranks threads (`SELECT thread_id, min(bm25(entries)) AS
  score FROM entries WHERE entries MATCH ? GROUP BY thread_id`, joined to `threads` for the
  filters and order, with `LIMIT ?`), then one per hit for its excerpts (`SELECT turn_id,
  snippet(entries, 0, '[', ']', '…', ?) FROM entries WHERE entries MATCH ? AND thread_id = ?
  ORDER BY bm25(entries) LIMIT ?`).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 10), each indexing two to four threads with `index_thread`:
1. `search("oil")` finds the oil thread with title, lead, state, dates and closing summary, and
   excerpts whose text contains `[oil]` (case as stored, brackets added by `snippet`).
2. Every word must match: `search("oil tuesday")` finds it; `search("oil zebra")` gives `[]`.
3. `search("")`, `search("!!")` give `[]`.
4. Ranking: a thread whose message is `"oil oil oil change"` ranks before one with a long
   message that mentions oil once among 40 other words.
5. Ties: two threads with identical text rank the newer `last_activity` first.
6. `lead="atlas"` keeps only atlas threads.
7. `since="2026-10-03"` keeps a thread active `2026-10-03T23:59:00+00:00` and drops one active
   `2026-10-02T23:59:00+00:00`; `until="2026-10-03T00:00:00+00:00"` keeps the first (date
   part compared).
8. `limit=1` gives one hit; `limit=0` gives one (clamped); `limit=50` gives at most 10 with 12
   matching threads.
9. A thread with five matching messages has three excerpts.
10. A query with FTS5 syntax (`'oil NEAR(change)'`, `'title:oil'`, `'"oil'`) never raises.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (tests 1, 2, 3), C2 (test 5: ties have a stated order), C4 (test 8:
  limit boundaries).
- `dates-and-times.md`: D10, D12 (test 7: date-only next to date-time, inclusive ends).
- `text-and-untrusted-input.md`: T3 (test 10).

## Do not
Change `index_thread`, `remove`, `fts_query`, any other file, or any signature.

## Done when
Every command under `checks` passes.
