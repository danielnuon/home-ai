---
id: c2-gate-batch-card
kind: fix
priority: 51
depends_on: [c1-gate-card]
allowed_paths:
  - src/control_center/backends/gate/cards.py
  - tests/control_center/test_gate_card_batch.py
checks:
  - python -m pytest -q tests/control_center/test_gate_card_batch.py tests/control_center/test_gate_card_single.py tests/control_center/test_gate_cards_interface.py
  - ruff check src/control_center/backends/gate/cards.py tests/control_center/test_gate_card_batch.py
  - ruff format --check src/control_center/backends/gate/cards.py tests/control_center/test_gate_card_batch.py
  - mypy src/control_center/backends/gate/cards.py
---
# Fold a batch's approval rows into one Brain card

## Goal
`src/control_center/backends/gate/cards.py` (decision 247): write the body of
`batch_card(batch_id, rows, excluded, now)` exactly as its docstring says, and test it in a new
file `tests/control_center/test_gate_card_batch.py`.

## How to work
- Read only `src/control_center/backends/gate/cards.py`. `card` is already written: call it,
  do not change it.
- `Approval` and `BatchMessage` are pydantic models in `control_center.contract.gate`.
  `BatchMessage(id=..., recipient=..., summary=..., included=...)`; `recipient` is a `str`, so use
  `item.recipient or ""` when a card has none. Build the result with
  `first.model_copy(update={...})` where `first = card(rows[0], now)`.
- `items = [card(r, now) for r in rows]`. `expires_at` is `min` over the items' `expires_at`
  that are not None (None if all are None); `held_until` is `max` over the non-None
  `held_until` values, or None.
- Delete the `_ = (...)` line and `_not_written()` call in `batch_card` and the `# noqa: DOC502`
  comment on its `def` line. Keep `_not_written`: `cards` still uses it.
- Change nothing else: `tests/control_center/test_gate_cards_interface.py` pins the docstrings.
- Test fixture: the block below verbatim, plus
  `from control_center.backends.gate.cards import BATCH_TITLE, batch_card` and a helper
  `two = [row(id="ap_1", batch_id="bt_1"), row(id="ap_2", batch_id="bt_1", action=...)]` where
  the second action is the default one with `to: [SAM]` (build it by copying; see test 2).

```python
import json
from datetime import UTC, datetime
from typing import Any

import pytest

from control_center.backends.gate.cards import FALLBACK_EMPLOYEE, card

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
PAT, SAM, KIM = "pat@example.org", "sam@example.org", "kim@example.org"


def row(action: dict[str, Any] | None = None, **columns: Any) -> dict[str, Any]:
    """A pending row as the gate's `pending` op returns it: a T2 reply to Pat by default."""
    base_action = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": [PAT],
            "cc": [],
            "bcc": [],
            "subject": "Re: Thursday",
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T2",
        "principal": "owner",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    base = {
        "id": "ap_1",
        "class": "R",
        "data_class": "internal",
        "principal": "owner",
        "task_id": "task-1",
        "action_json": json.dumps(action or base_action),
        "action_sha256": "b" * 64,
        "requested_by": "aitools",
        "rendered_card": "aitools asks to run mail.send",
        "status": "pending",
        "requested_at": 1000.0,
        "expires_at": 8200.0,
        "held_until": None,
        "batch_id": None,
    }
    return base | columns
```

- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 9), exact values:
1. Two rows, nothing excluded: id `bt_1`, title `Send 2 messages` (`BATCH_TITLE.format(count=2)`),
   recipient None, state `pending`, `batch` ids `["ap_1", "ap_2"]`, all `included` True.
2. The second message's recipient is `SAM` and its summary is that row's `rendered_card`.
3. `excluded={"ap_2"}` unticks only `ap_2`; `excluded={"ap_9"}` (not in the batch) unticks none.
4. One row with class `C` makes `needs_step_up` True; none does not.
5. `expires_at`: rows with 8200.0 and 7000.0 give the 7000 s time (01:56:40 UTC 1970-01-01).
6. `held_until`: rows with None and 4600.0 give 4600 s; both None gives None; 4600 and 5000
   give 5000 s.
7. A single-row batch still has title `Send 1 messages` and one message.
8. `excluded` is not changed by the call (pass a set, compare after).
9. The input rows are not changed (compare a deep copy).

## Do not
Change any other function, any constant, any docstring or signature.

## Done when
Every command under `checks` passes.
