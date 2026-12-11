---
id: pt2-send-items-props
kind: test
priority: 71
allowed_paths:
  - tests/aiplatform/test_personal_send_items_props.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_send_items_props.py
  - ruff check tests/aiplatform/test_personal_send_items_props.py
  - ruff format --check tests/aiplatform/test_personal_send_items_props.py
---
# Property tests: a send never goes out unless it matches its approval

## Goal
Write Hypothesis property tests for `ItemSendPath.send` in
`src/aiplatform/personal/send_items.py` (decision 248), in a new file
`tests/aiplatform/test_personal_send_items_props.py`. Change no source file.

## How to work
- Read only `grep -n "def \|^class \|^[A-Z_]* = " src/aiplatform/personal/send_items.py` and
  `sed -n '/^class ItemSendPath/,$p' src/aiplatform/personal/send_items.py`.
- Fixture (verbatim):

```python
import sqlite3
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.personal.send_items import (
    INVITE,
    TEXT,
    ItemSendPath,
    ItemStore,
    MockItemSender,
    OutgoingInvite,
    OutgoingText,
    SendError,
    invite_action,
    text_action,
)

INV = OutgoingInvite(
    account="icloud",
    principal="owner",
    attendees=("pat@example.org",),
    title="Coffee",
    start="2026-12-14T09:00:00-08:00",
    end="2026-12-14T09:30:00-08:00",
)
TXT = OutgoingText(account="phone", principal="owner", to=("+15551230000",), body="Hi")
CONTEXT = {
    "workspace": "personal",
    "data_class": "internal",
    "task_id": "t",
    "tier": "T2",
    "class": "R",
}


class Gate:
    """Counts redeems."""

    def __init__(self) -> None:
        """None yet."""
        self.redeemed = 0

    def redeem(self, approval_id: str, token: str, action: dict[str, Any]) -> None:
        """Count one."""
        del approval_id, token, action
        self.redeemed += 1


def world() -> tuple[ItemStore, Gate, MockItemSender, ItemSendPath]:
    """A fresh store with both copies kept, a gate, a sender and the send path."""
    store = ItemStore(sqlite3.connect(":memory:", isolation_level=None), lambda: 7.0)
    store.keep(INVITE, INV)
    store.keep(TEXT, TXT)
    gate, sender = Gate(), MockItemSender()
    return store, gate, sender, ItemSendPath(store, gate, {INVITE: sender, TEXT: sender})
```
- The approved actions are `invite_action(INV, "invitation", CONTEXT)` and
  `text_action(TXT, "reply", CONTEXT)`. Build a fresh `world()` inside each example.
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Properties (about 5):
1. For the invite action, replacing any one of the arg keys `event_sha256, account, principal,
   attendees, title, start, end` (`st.sampled_from`) with a different value (`st.text()` for
   strings, `st.lists(st.text(), max_size=3)` for attendees; skip with `assume` when equal)
   raises `SendError`, and `gate.redeemed == 0` and `sender.sent == []`.
2. The same for the text action and keys `message_sha256, account, principal, to`.
3. The unchanged actions send exactly once; a second send of either raises `SendError` and the
   redeem count stays 2.
4. Any `tool` other than the two (`st.text()`, `assume` not in them) raises `SendError` with no
   redeem.
5. Swapping the hash fields (an invite action naming the text's hash) raises `SendError`.

## Do not
Change any source file or other test file.

## Done when
Every command under `checks` passes.
