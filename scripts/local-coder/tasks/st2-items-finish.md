---
id: st2-items-finish
kind: fix
priority: 63
depends_on: [st1-items-get]
allowed_paths:
  - src/aiplatform/personal/send_items.py
  - tests/aiplatform/test_personal_items_finish.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_items_finish.py tests/aiplatform/test_personal_send_items.py
  - ruff check src/aiplatform/personal/send_items.py tests/aiplatform/test_personal_items_finish.py
  - ruff format --check src/aiplatform/personal/send_items.py tests/aiplatform/test_personal_items_finish.py
  - mypy src/aiplatform/personal/send_items.py
---
# Record how an invitation or text send ended

## Goal
`src/aiplatform/personal/send_items.py` (decision 248, Phase 16.4): write the body of `ItemStore.finish` exactly as its docstring says, and delete the last stub helper. Test it in a new
file `tests/aiplatform/test_personal_items_finish.py`.

## How to work
- Read only: `grep -n "def \|^class \|^[A-Z_]* = " src/aiplatform/personal/send_items.py`, then
  `sed -n` the lines of the function you write and of `_not_written`. Do not read `send_path.py`,
  the gate, or other tests.
- `tests/aiplatform/test_personal_send_items.py` pins every function Claude wrote and every stub
  docstring: change nothing but the body you are told to write.
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.
- Fixture for your new test file (verbatim; drop imports you do not use):

```python
import json
import sqlite3

import pytest

from aiplatform.personal.send_items import (
    INVITE,
    TEXT,
    ItemStore,
    OutgoingInvite,
    OutgoingText,
    SendError,
    item_hash,
)

INV = OutgoingInvite(
    account="icloud",
    principal="owner",
    attendees=("pat@example.org",),
    title="Coffee",
    start="2026-12-14T09:00:00-08:00",
    end="2026-12-14T09:30:00-08:00",
    notes="Corner table.",
)
TXT = OutgoingText(account="phone", principal="owner", to=("+15551230000",), body="On my way.")
CONTEXT = {
    "workspace": "personal",
    "data_class": "internal",
    "task_id": "task-1",
    "tier": "T2",
    "class": "R",
}
```
- Body (same rules as the mail outbox):
  - `status` not in `("sent", "failed")` raises `SendError` before any query.
  - `UPDATE sent_items SET status = ?, message_id = ?, error = ?, done_at = ? WHERE sha256 = ?
    AND status = 'sending' AND approval_id = ?` with `error or None` and `self.clock()`.
  - `cursor.rowcount != 1` raises `SendError("that copy is not being sent under this approval")`.
- Delete the `_ = (...)` line, the `_not_written()` call and the `# noqa: DOC502 ...` comment
  in `finish`, AND the whole `_not_written` function plus `NoReturn` from the `typing` import
  (nothing uses them now).
- Seed with `store = ItemStore(sqlite3.connect(":memory:", isolation_level=None), lambda: 7.0)`,
  `digest = store.keep(TEXT, TXT)` and `store.claim(digest, "ap_1")`. Read rows with
  `store.conn.execute("SELECT * FROM sent_items").fetchone()`.

## Do
Tests (about 8):
1. `finish(digest, "sent", approval_id="ap_1", message_id="m-1", error="")` sets status `sent`,
   message_id `m-1`, error None, done_at 7.0.
2. `"failed"` with `message_id=None, error="boom"` stores error `boom`.
3. A second finish after `sent` raises `SendError` and leaves the row unchanged.
4. A kept copy never claimed raises `SendError` and stays `kept`.
5. Another approval id (`ap_2`) raises `SendError`; the row stays `sending`.
6. `status="kept"` and `status="sending"` raise `SendError` (parametrize); the row stays.
7. An unknown hash raises `SendError`.
8. `approval_id="ap_1' OR '1'='1"` raises `SendError`; the row stays `sending`.

## Do not
Change any other function, the schema, `test_personal_send_items.py`, any docstring or signature.

## Done when
Every command under `checks` passes.
