---
id: pt1-card-fold-props
kind: test
priority: 70
allowed_paths:
  - tests/control_center/test_gate_card_props.py
checks:
  - python -m pytest -q tests/control_center/test_gate_card_props.py
  - ruff check tests/control_center/test_gate_card_props.py
  - ruff format --check tests/control_center/test_gate_card_props.py
---
# Property tests for folding gate rows into Brain cards

## Goal
Write Hypothesis property tests for `cards(rows, excluded, now)` in
`src/control_center/backends/gate/cards.py` (decision 247), in a new file
`tests/control_center/test_gate_card_props.py`. Change no source file.

## How to work
- Read only `sed -n '/^def cards/,$p' src/control_center/backends/gate/cards.py` and the
  `row(...)` fixture below. Do not read other tests.
- Fixture (verbatim):

```python
import json
from datetime import UTC, datetime
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from control_center.backends.gate.cards import cards

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def row(approval_id: str, batch_id: str | None) -> dict[str, Any]:
    """A pending T2 reply row as the gate's `pending` op returns it."""
    action = {
        "tool": "mail.send",
        "args": {
            "draft_sha256": "a" * 64,
            "account": "icloud",
            "principal": "owner",
            "to": ["pat@example.org"],
            "cc": [],
            "bcc": [],
            "subject": "Hi",
            "kind": "reply",
        },
        "workspace": "personal",
        "tier": "T2",
    }
    return {
        "id": approval_id,
        "class": "R",
        "data_class": "internal",
        "principal": "owner",
        "action_json": json.dumps(action),
        "rendered_card": f"card {approval_id}",
        "requested_at": 1000.0,
        "expires_at": 8200.0,
        "held_until": None,
        "batch_id": batch_id,
    }


layouts = st.lists(st.sampled_from([None, "bt_1", "bt_2", "bt_3"]), max_size=12)
"""Each element is one row's batch id (None for a single card); row ids are ap_0, ap_1, ..."""
```
- Build rows with `[row(f"ap_{i}", b) for i, b in enumerate(layout)]`.
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Properties (about 6), each `@given(layouts)` (add a second strategy where said):
1. Every row id appears exactly once: as a single card's id, or as one message id in a batch card.
2. The number of cards equals the singles plus the distinct batch ids.
3. Card order follows each card's first row: the first row index of each card is increasing.
4. A batch card's message ids are its rows' ids in incoming order.
5. With `excluded` drawn as a random subset of row ids put under every batch id, a message is
   `included` exactly when its id is not in that subset.
6. Single cards never have `batch` set; batch card ids always start with `bt_`.

## Do not
Change any source file or other test file.

## Done when
Every command under `checks` passes.
