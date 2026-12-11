---
id: st1-items-get
kind: fix
priority: 62
depends_on: [tx1-text-json]
allowed_paths:
  - src/aiplatform/personal/send_items.py
  - tests/aiplatform/test_personal_items_get.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_items_get.py tests/aiplatform/test_personal_send_items.py
  - ruff check src/aiplatform/personal/send_items.py tests/aiplatform/test_personal_items_get.py
  - ruff format --check src/aiplatform/personal/send_items.py tests/aiplatform/test_personal_items_get.py
  - mypy src/aiplatform/personal/send_items.py
---
# Load a stored invitation or text by hash

## Goal
`src/aiplatform/personal/send_items.py` (decision 248, Phase 16.4): write the body of `ItemStore.get` exactly as its docstring says. Test it in a new
file `tests/aiplatform/test_personal_items_get.py`.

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
- Table `sent_items(sha256 PK, tool, item_json, status, approval_id, message_id, error,
  kept_at, done_at)`; `row_factory` is `sqlite3.Row`.
- Body: `SELECT tool, item_json, status FROM sent_items WHERE sha256 = ?` (a parameter, never
  string formatting); no row raises `KeyError(digest)`; return the three values as a tuple.
- Delete the `_ = digest` line, the `_not_written()` call and the `# noqa: DOC502 ...` comment
  after its docstring. Keep `_not_written` itself.
- Seed with `store = ItemStore(sqlite3.connect(":memory:", isolation_level=None), lambda: 7.0)`
  and `digest = store.keep(TEXT, TXT)` (keep is written).

## Do
Tests (about 6):
1. `get` of a kept text returns `("messages.send", <json>, "kept")` and `json.loads` of the
   middle value has `body` `"On my way."`.
2. A kept invitation returns tool `calendar.invite`.
3. An unknown hash raises `KeyError`.
4. After `store.claim(digest, "ap_1")` the status is `sending`.
5. `get("x' OR '1'='1")` raises `KeyError` (no injection).
6. Two kept items are each returned by their own hash.

## Do not
Change any other function, the schema, `test_personal_send_items.py`, any docstring or signature.

## Done when
Every command under `checks` passes.
