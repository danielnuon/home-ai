---
id: ci1-invite-json
kind: fix
priority: 60
allowed_paths:
  - src/aiplatform/personal/send_items.py
  - tests/aiplatform/test_personal_invite_json.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_invite_json.py tests/aiplatform/test_personal_send_items.py
  - ruff check src/aiplatform/personal/send_items.py tests/aiplatform/test_personal_invite_json.py
  - ruff format --check src/aiplatform/personal/send_items.py tests/aiplatform/test_personal_invite_json.py
  - mypy src/aiplatform/personal/send_items.py
---
# Read and request a stored calendar invitation

## Goal
`src/aiplatform/personal/send_items.py` (decision 248, Phase 16.4): write the bodies of `invite_from_json` and `invite_action` exactly as their docstrings say. Test it in a new
file `tests/aiplatform/test_personal_invite_json.py`.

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
- `invite_from_json`: `data = json.loads(text)`, then `OutgoingInvite(account=data["account"], ...)`
  with every field by name and `attendees=tuple(data["attendees"])`.
- `invite_action`: build the dict the docstring shows; `**invite_args(invite)` supplies account,
  principal, attendees (a list), title, start and end. Copy the five context keys by name.
- In each, delete the `_ = (...)` line, the `_not_written()` call and the `# noqa: DOC502 ...`
  comment on its `def` line. Keep `_not_written` itself (other stubs use it).

## Do
Tests (about 8):
1. `invite_from_json(json.dumps(dataclasses.asdict(INV)))` equals `INV` (round trip), and its
   `attendees` is a tuple.
2. A JSON missing `title` raises `KeyError`.
3. `invite_action(INV, "invitation", CONTEXT)` equals a literal dict you write out in the test
   (tool `calendar.invite`, args with `event_sha256` = `item_hash(INVITE, INV)`, account, principal,
   attendees list, title, start, end, kind; principal; the five context keys). No other keys.
4. Its args keys are exactly `{"event_sha256", "account", "principal", "attendees", "title",
   "start", "end", "kind"}` (the gate refuses any other key).
5. `notes` and `location` are not in the args.
6. Changing `INV.notes` changes `args["event_sha256"]`.
7. A context with an extra key (`"x": "y"`) does not copy it.
8. A context missing `tier` raises `KeyError`.

## Do not
Change any other function, the schema, `test_personal_send_items.py`, any docstring or signature.

## Done when
Every command under `checks` passes.
