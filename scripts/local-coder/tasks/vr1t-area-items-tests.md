---
id: vr1t-area-items-tests
kind: test
priority: 40
steps: 90
minutes: 40
data_class: public
replaces: [vr1-area-items]
allowed_paths:
  - tests/aiplatform/test_vault_rollup.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_rollup.py tests/aiplatform/test_vault_interfaces.py
  - ruff check tests/aiplatform/test_vault_rollup.py
  - ruff format --check tests/aiplatform/test_vault_rollup.py
---
# Vault rollups: tests for `area_items`

## Goal
`area_items` in `src/aiplatform/vault/rollup.py` is written (by Claude, after vr1 outgrew the
context). Write tests in a NEW file `tests/aiplatform/test_vault_rollup.py`. Do not change
any file under `src/`.

## What to read (line ranges only, never whole files)
- `sed -n 54,90p src/aiplatform/vault/rollup.py` (the `area_items` docstring: the rules).
- Do NOT read `src/aiplatform/vault/index.py` or `notes.py`; everything you need is below.

## Building test data (copy this helper)
```python
import sqlite3
from datetime import date

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note, Task
from aiplatform.vault.rollup import MAX_ITEMS, Item, area_items

TODAY = date(2026, 12, 17)


def _index() -> Index:
    """A migrated in-memory index."""
    idx = Index(sqlite3.connect(":memory:", isolation_level=None))
    idx.migrate()
    return idx


def _add(idx: Index, rel: str, mtime: float = 1.0, **fields: object) -> None:
    """Index one note in area ``home`` unless ``area`` is given; type defaults to project."""
    fields.setdefault("type", "project")
    fields.setdefault("area", "home")
    idx.upsert(
        Note(rel=rel, cls=DataClass.INTERNAL, title=f"T {rel}", **fields),  # type: ignore[arg-type]
        "body",
        mtime,
    )
```
`Note` keyword fields you may pass: `type`, `area`, `status`, `due` (a `date`),
`next_action`, `lead_days` (int), `tasks` (a tuple of `Task(text, done, line)`).
`Item` has fields `rel, title, due, detail`. The result has tuples `open_projects`,
`overdue`, `due_soon`, `waiting`, `obligations` and `last_activity`.

## Tests (one function each, one-line docstring, `-> None`, exact values)
1. Active project with next_action "call" -> `open_projects == (Item("p", "T p", None, "call"),)`.
2. Project due 2026-12-10 status active is in overdue; same with status done is not;
   status dropped is not.
3. Task note (`type="task"`) due 2026-12-24 is in due_soon; due 2026-12-25 is not.
4. Project with no status and due 2026-12-01 is in overdue.
5. A `type="note"` due 2026-12-01 with tasks `(Task("fix", False, 7), Task("old", True, 8))`:
   overdue is exactly `(Item("n#L7", "fix", date(2026, 12, 1), "T n"),)` (the note itself is
   not listed because its type is not project or task).
6. Note with status waiting and next_action "ask" -> waiting has detail "ask".
7. Obligations (`type="obligation"`): due 2026-12-25 lead_days 14 -> detail "due in 8 days";
   due 2026-12-25 lead_days 3 -> absent; due 2026-12-17 no lead_days -> "due today";
   due 2026-12-01 -> "overdue".
8. Sorting: overdue projects due 12-05 "b", 12-05 "a", 12-01 "c" come out c, a, b; in
   open_projects a project with no due comes after one with a due.
9. A note in area "other" is not in area "home"'s rollup; last_activity is the largest
   mtime (add mtimes 1.0 and 5.0 -> 5.0); `area_items(idx, "empty", TODAY).last_activity`
   is None and all its lists are `()`.
10. 60 overdue projects -> `len(overdue) == MAX_ITEMS`.

Run `ruff format tests/aiplatform/test_vault_rollup.py` before finishing.
