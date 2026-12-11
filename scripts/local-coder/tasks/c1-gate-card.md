---
id: c1-gate-card
kind: fix
priority: 50
allowed_paths:
  - src/control_center/backends/gate/cards.py
  - tests/control_center/test_gate_card_single.py
checks:
  - python -m pytest -q tests/control_center/test_gate_card_single.py tests/control_center/test_gate_cards_interface.py
  - ruff check src/control_center/backends/gate/cards.py tests/control_center/test_gate_card_single.py
  - ruff format --check src/control_center/backends/gate/cards.py tests/control_center/test_gate_card_single.py
  - mypy src/control_center/backends/gate/cards.py
---
# Turn one gate approval row into a Brain card

## Goal
`src/control_center/backends/gate/cards.py` (decision 247): write the body of `card(row, now)`
exactly as its docstring says, and test it in a new file
`tests/control_center/test_gate_card_single.py`.

## How to work
- Read only `src/control_center/backends/gate/cards.py` (about 130 lines). Do not read other
  source files; everything else you need is here.
- `Approval` (in `control_center.contract.gate`) is a pydantic model; build it with keywords:
  `id, title, employee_name, department, domain, data_class, approval_class, tier, principal,
  recipient, summary, draft, expires_at, held_until, needs_step_up, state`. Leave every other
  field at its default.
- `from aiplatform.approval_gate import outbound` gives `outbound.OUTBOUND_TOOLS` (a frozenset of
  tool names), `outbound.recipients(tool, args) -> tuple[str, ...]` and `outbound.OutboundError`.
- Body outline:
  - `action = json.loads(row["action_json"])`, `tool = action["tool"]`, `args = action["args"]`.
  - `family = tool.split(".", 1)[0]`; `role = action.get("role")`.
  - recipient: only when `tool in outbound.OUTBOUND_TOOLS`; wrap `outbound.recipients` in
    `try/except outbound.OutboundError` and use None on error. A helper `_recipient(tool, args)`
    is fine (give it a one-line docstring).
  - `tier = action.get("tier") if action.get("tier") in ("T2", "T3") else None`.
  - `needs_step_up = row["class"] == "C" or row["data_class"] == "restricted"`.
- Delete the `_ = (row, now)` line, the `_not_written()` call in `card` and the
  `# noqa: DOC502 ...` comment on `card`'s `def` line. Keep `_not_written` itself: the other
  builders still use it. `now` stays unused: write `del now` as the body's first line.
- Change nothing else: `tests/control_center/test_gate_cards_interface.py` pins the docstrings,
  `when` and the constants.
- Test fixture (verbatim):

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
Tests (about 10), each asserting the exact value:
1. Default row: id `ap_1`, title `Send an email`, employee `FALLBACK_EMPLOYEE`, department
   `personal`, domain `personal`, tier `T2`, recipient `PAT`, summary `aitools asks to run
   mail.send`, draft None, state `pending`, needs_step_up False, principal `owner`.
2. `expires_at` is `datetime(1970, 1, 1, 2, 16, 40, tzinfo=UTC)` (8200 s) and `held_until` None;
   with `held_until=4600.0` it is 01:16:40 UTC on 1970-01-01.
3. `to: [PAT, SAM, KIM]` gives recipient `"pat@example.org and 2 more"`; `to: [PAT], cc: [SAM]`
   gives `"pat@example.org and 1 more"`.
4. A non-normalized address (`"Pat@Example.org"`) gives recipient None (no exception).
5. A non-send tool (`"repo.push"`, args `{}`) gives title `Run repo.push`, department
   `engineering`, recipient None.
6. `calendar.invite` and `messages.send` titles come from the constant (parametrize; args `{}`
   so recipient is None).
7. `role: "Chrono"` gives employee `Chrono`; `role: ""` and `role: 5` give `FALLBACK_EMPLOYEE`.
8. needs_step_up: class `C` True; data_class `restricted` True; class `P` internal False.
9. tier `T1` or missing gives None; `T3` gives `T3`.
10. `principal=None` in the row gives principal `""`.

## Do not
Change any other function, any constant, any docstring or signature.

## Done when
Every command under `checks` passes.
