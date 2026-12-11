---
id: tx1-text-json
kind: fix
priority: 61
depends_on: [ci1-invite-json]
allowed_paths:
  - src/aiplatform/personal/send_items.py
  - tests/aiplatform/test_personal_text_json.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_text_json.py tests/aiplatform/test_personal_send_items.py
  - ruff check src/aiplatform/personal/send_items.py tests/aiplatform/test_personal_text_json.py
  - ruff format --check src/aiplatform/personal/send_items.py tests/aiplatform/test_personal_text_json.py
  - mypy src/aiplatform/personal/send_items.py
---
# Read and request a stored text message

## Goal
`src/aiplatform/personal/send_items.py` (decision 248, Phase 16.4): write the bodies of `text_from_json` and `text_action` exactly as their docstrings say. Test it in a new
file `tests/aiplatform/test_personal_text_json.py`.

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
- `text_from_json`: `data = json.loads(text)`, then `OutgoingText(account=data["account"], ...)`
  with every field by name and `to=tuple(data["to"])`.
- `text_action`: build the dict the docstring shows; `**text_args(text)` supplies account,
  principal and to (a list). Copy the five context keys by name.
- In each, delete the `_ = (...)` line, the `_not_written()` call and the `# noqa: DOC502 ...`
  comment on its `def` line. Keep `_not_written` itself (other stubs use it).

## Do
Tests (about 8):
1. `text_from_json(json.dumps(dataclasses.asdict(TXT)))` equals `TXT`, and its `to` is a tuple.
2. A JSON missing `body` raises `KeyError`.
3. `text_action(TXT, "reply", CONTEXT)` equals a literal dict you write out in the test (tool
   `messages.send`, args with `message_sha256` = `item_hash(TEXT, TXT)`, account, principal, to
   list, kind; principal; the five context keys). No other keys.
4. Its args keys are exactly `{"message_sha256", "account", "principal", "to", "kind"}`.
5. The body is not in the args (`"On my way." not in json.dumps(action)`).
6. Changing the body changes `args["message_sha256"]`.
7. A context with an extra key does not copy it.
8. A context missing `class` raises `KeyError`.

## Do not
Change any other function, the schema, `test_personal_send_items.py`, any docstring or signature.

## Done when
Every command under `checks` passes.
