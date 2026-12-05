---
id: c1a-personal-store-tests
kind: tests
allowed_paths:
  - tests/aiplatform/test_personal_store.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_store.py
  - ruff check tests/aiplatform/test_personal_store.py
  - ruff format --check tests/aiplatform/test_personal_store.py
---
# Add tests for personal.db records, history and undo

## Goal
`src/aiplatform/personal/store.py` (`open_store`, `Records`) and its schema in
`src/aiplatform/personal/schema.py` are new and have no tests (spec 20.4, 20.12, 23.5).

## How to work
- Read only: `cat src/aiplatform/personal/store.py` and
  `sed -n 30,80p src/aiplatform/personal/schema.py`. Do not read other source files.
- Write the file in three parts (`cat <<'EOF' > file`, then `>>` twice), running pytest after each.
- Never wrap lines by hand: finish with `ruff format <file>` and `ruff check --fix <file>`.

## Do
Create `tests/aiplatform/test_personal_store.py` with a one-line module docstring naming spec 20.12
and 23.5. Start with exactly this:

```python
import sqlite3
import stat
from pathlib import Path

import pytest

from aiplatform.personal.store import (
    RecordError,
    Records,
    SchemaTooNewError,
    UndoConflictError,
    migrate,
    open_store,
)


@pytest.fixture
def records(tmp_path: Path) -> Records:
    """A fresh store with the Owner and one parent as principals."""
    r = Records(open_store(tmp_path / "personal.db"), clock=lambda: "2026-12-05T08:00:00Z")
    r.insert(
        "principals", {"id": "me", "display_name": "Me", "relationship": "self"}, actor="owner"
    )
    r.insert(
        "principals", {"id": "mom", "display_name": "Mom", "relationship": "parent"}, actor="owner"
    )
    return r


def new_case(r: Records, actor: str = "PO-2", principal: str = "me") -> str:
    """Add an open case and return its id."""
    values = {
        "domain": "home",
        "principal": principal,
        "title": "Fix the sink",
        "source": "owner",
        "created": "2026-12-05T08:00:00Z",
        "updated": "2026-12-05T08:00:00Z",
    }
    return r.insert("cases", values, actor=actor)
```

Tests (plain functions taking the `records` fixture unless said otherwise, each with a one-line
docstring):
1. `open_store` creates the file with mode `0o600` (`stat.S_IMODE(path.stat().st_mode)`), and
   `PRAGMA journal_mode` returns `"wal"` (use `tmp_path`, not the fixture).
2. `migrate` on a connection whose `PRAGMA user_version` was set to 99 raises `SchemaTooNewError`
   (use a plain `sqlite3.connect(tmp_path / "x.db")`).
3. A case is stored with status `"open"` and assignee `"owner"` by default (`records.get`).
4. A case whose principal is `"nobody"` raises `sqlite3.IntegrityError` (foreign key).
5. A second principal with relationship `"self"` raises `sqlite3.IntegrityError` (one Owner).
6. A case with status `"lost"` raises `sqlite3.IntegrityError` (CHECK).
7. `insert` into `"memory_events"` and into `"bogus"` both raise `RecordError` (not tracked);
   `insert` into `"cases"` with an extra key `"colour"` raises `RecordError`;
   `update` with `{"id": "x"}` raises `RecordError`; `update` of a missing id raises `RecordError`.
8. History: after `new_case`, then `update(..., {"status": "scheduled"}, actor="PO-2")`, then
   `delete(..., actor="PO-2")`, `history("cases", cid)` has 3 rows; row 0 has `before is None`,
   row 1 has `before["status"] == "open"` and `after["status"] == "scheduled"`, row 2 has
   `after is None`; every row has `actor == "PO-2"` and `time == "2026-12-05T08:00:00Z"`.
9. Undo of an update: after `new_case` and an update to `"scheduled"`, `undo_last()` returns a row
   with `actor == "undo"` and `after["status"] == "open"`, and the case's status is `"open"` again;
   the updated history row now has `reverted_by` equal to the returned row's `id`.
10. Undo walks back: a second `undo_last()` removes the case (`get` returns None); a third returns
    `None` (the principals were added by `"owner"`, which undo never picks).
11. Undo of a delete puts the record back unchanged: compare `get` before the delete with `get`
    after `undo_last()`.
12. The Owner's own edits are not undone: `new_case(actor="owner")` then `undo_last()` returns None.
13. Undo refuses to overwrite a later edit: `new_case` (actor `"PO-2"`), then
    `update(..., {"title": "Fix the sink today"}, actor="owner")`; `undo_last()` picks the
    `PO-2` insert, finds the record changed, and raises `UndoConflictError`; the title is still
    `"Fix the sink today"`.
14. A failed write leaves no history: count `record_history` rows, then try a case with principal
    `"nobody"` (expect `sqlite3.IntegrityError`); the count is unchanged
    (`records.conn.execute("SELECT count(*) FROM record_history").fetchone()[0]`).

## Do not
Change any file other than the new test file. Do not change `store.py` or `schema.py`.

## Done when
Every command under `checks` passes.
