---
id: t6a-threads-overview
kind: fix
priority: 42
allowed_paths:
  - src/control_center/backends/engine/work.py
  - tests/control_center/test_engine_work.py
checks:
  - python -m pytest -q tests/control_center/test_engine_work.py
  - ruff check src/control_center/backends/engine/work.py tests/control_center/test_engine_work.py
  - ruff format --check src/control_center/backends/engine/work.py tests/control_center/test_engine_work.py
  - mypy src/control_center/backends/engine/work.py
---
# Build Work's Threads view from the engine's threads

## Goal
`overview` in `src/control_center/backends/engine/work.py` (spec 15.8.9, Phase 9 slice 6,
decision 231) still has the body `_not_written()`. Implement it exactly as its
docstring says, delete `_not_written` and the `NoReturn` import, and test it in a new file `tests/control_center/test_engine_work.py`.

## How to work
- Read only `work.py` (it is short), `STATE_ORDER` in
  `src/aiplatform/pipeline_engine/endpoints.py` (lines 25-35), and `thread_contract` at the top
  of `src/control_center/backends/engine/chat.py` (lines 35-70). Nothing else.
- Once `overview` uses `STATE_ORDER` and `thread_contract`, remove the two
  `# noqa: F401 (overview)` comments, and add `from datetime import timedelta` to the existing
  datetime import.
- Parse times with `datetime.fromisoformat`. Pass a copy (`{**view, "state": "resolved"}`) for
  an `archived` view; never change the caller's dicts.
- Build views in tests with this helper, verbatim:

```python
from datetime import UTC, datetime, timedelta
from typing import Any

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def view(
    tid: str,
    state: str,
    *,
    last: datetime = NOW,
    resolved: datetime | None = None,
    archived: datetime | None = None,
) -> dict[str, Any]:
    return {
        "id": tid,
        "title": f"Thread {tid}",
        "lead": "atlas",
        "kind": "conversation",
        "state": state,
        "data_class": "internal",
        "temporary": False,
        "learn": True,
        "parent_thread": None,
        "created": "2026-12-01T09:00:00+00:00",
        "last_activity": last.isoformat(),
        "outcome": "done" if resolved else None,
        "resolved_at": resolved.isoformat() if resolved else None,
        "archived_at": archived.isoformat() if archived else None,
        "blocked_code": None,
        "waiting_on": None,
        "sessions": [],
    }


def ids(threads) -> list[str]:
    return [t.id for t in threads]
```
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 10):
1. `overview([], NOW)` gives three empty lists.
2. Open order follows `STATE_ORDER`: views in states `idle`, `blocked`, `working`, `needs_owner`,
   `waiting`, `paused`, `review_ready` (ids `a`..`g` in that input order) give open ids
   `["b", "d", "f", "c", "g", "e", "a"]`.
3. Two `working` views, `x` with `last=NOW - timedelta(hours=2)` and `y` with `last=NOW`, give
   open ids `["y", "x"]` (newest first).
4. A `resolved` view resolved `NOW - timedelta(days=1)` is in `recently_resolved`; one resolved
   `NOW - timedelta(days=7)` exactly is in `archived` (the boundary is "later than"); one
   resolved `NOW - timedelta(days=6, hours=23)` is recent.
5. A `resolved` view with `archived_at` set and resolved one hour ago is in `archived`.
6. A view with state `archived` is in `archived`, and its `Thread.state` is `"resolved"`; the
   input dict still has `"state": "archived"` afterwards.
7. Recently resolved and archived are newest `resolved_at` first (two of each).
8. A view with state `"hibernating"` (not a known state) is in none of the lists, and the other
   views are still returned.
9. The `Thread` objects are what `thread_contract` gives: for one `needs_owner` view, the
   result's `open[0] == thread_contract(view("n", "needs_owner"))`.
10. Times with different offsets compare as instants: a `working` view with
    `last_activity="2026-12-10T05:00:00-08:00"` (13:00 UTC) is listed before one with
    `"2026-12-10T12:30:00+00:00"`. Set `last_activity` directly on the dict for this test.

A Hypothesis test (`@given`, `max_examples=200`): for any list of views built from
`st.lists(st.tuples(st.sampled_from([*STATE_ORDER, "archived"]), st.integers(0, 30)), max_size=12)`
(state, days ago; resolved and archived states get `resolved=NOW - timedelta(days=d)`, the
others `last=NOW - timedelta(days=d)`; ids `f"t{i}"`), every input id appears in exactly one of
the three lists, and no open thread has state `resolved`.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (tests 1, 2), C2 (test 3; ties keep any order, so avoid exact ties),
  C5 (test 8: an unknown entry is skipped and the others stay), C6 (test 2).
- `dates-and-times.md`: D12 (test 4, the 7-day boundary), D10/D5 (test 10, mixed offsets).
  D1-D4 and D6-D9, D11 concern calendars and schedules, not this list.

## Do not
Change `EngineWork`, `RECENT_DAYS`, `NOT_YET`, any other file, or any docstring or signature.

## Done when
Every command under `checks` passes.
