---
id: c3-gate-card-list
kind: fix
priority: 52
depends_on: [c2-gate-batch-card]
allowed_paths:
  - src/control_center/backends/gate/cards.py
  - tests/control_center/test_gate_card_list.py
checks:
  - python -m pytest -q tests/control_center/test_gate_card_list.py tests/control_center/test_gate_card_batch.py tests/control_center/test_gate_card_single.py tests/control_center/test_gate_cards_interface.py
  - ruff check src/control_center/backends/gate/cards.py tests/control_center/test_gate_card_list.py
  - ruff format --check src/control_center/backends/gate/cards.py tests/control_center/test_gate_card_list.py
  - mypy src/control_center/backends/gate/cards.py
---
# List every pending approval as Brain cards

## Goal
`src/control_center/backends/gate/cards.py` (decision 247): write the body of
`cards(rows, excluded, now)` exactly as its docstring says, test it in a new file
`tests/control_center/test_gate_card_list.py`, and remove the last stub helper.

## How to work
- Read only `src/control_center/backends/gate/cards.py`. `card` and `batch_card` are written:
  call them, do not change them.
- Body outline: walk `rows` once. Keep `order: list[str | None]`-style placeholders or an
  ordered dict keyed by the row id (single) or batch id (batch) so each batch lands where its
  first row was; collect each batch's rows in incoming order; then build the cards.
- Delete the `_ = (...)` line and `_not_written()` call in `cards`, the `# noqa: DOC502` comment
  on its `def` line, AND the whole `_not_written` function plus `NoReturn` from the `typing`
  import (nothing uses them now).
- Change nothing else: `tests/control_center/test_gate_cards_interface.py` pins the docstrings.
- Test fixture: the block below verbatim, plus
  `from control_center.backends.gate.cards import cards`.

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
Tests (about 8), exact values:
1. No rows gives `[]`.
2. Three single rows `ap_1, ap_2, ap_3` give three cards with those ids in that order.
3. Rows `ap_1` (single), `ap_2`/`ap_3` (batch `bt_1`), `ap_4` (single) give ids
   `["ap_1", "bt_1", "ap_4"]`, and `bt_1`'s messages are `["ap_2", "ap_3"]`.
4. Interleaved batches: `ap_1 bt_1`, `ap_2 bt_2`, `ap_3 bt_1`, `ap_4 bt_2` give
   `["bt_1", "bt_2"]` with messages `["ap_1", "ap_3"]` and `["ap_2", "ap_4"]`.
5. `excluded={"bt_1": {"ap_3"}}` unticks `ap_3` only; a batch missing from `excluded` has all
   ticked.
6. An `excluded` entry for a single card's id changes nothing.
7. A batch with one pending row still becomes a batch card (id `bt_1`, one message).
8. The number of cards equals singles plus distinct batch ids (parametrize two layouts).

## Do not
Change any other function, any constant, any docstring or signature.

## Done when
Every command under `checks` passes.
