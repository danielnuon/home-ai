---
id: o4b-tier-props
kind: fix
priority: 45
replaces: [o4-send-tier-properties]
allowed_paths:
  - tests/aiplatform/test_approval_gate_outbound_props_b.py
checks:
  - python -m pytest -q tests/aiplatform/test_approval_gate_outbound_props_b.py
  - ruff check tests/aiplatform/test_approval_gate_outbound_props_b.py
  - ruff format --check tests/aiplatform/test_approval_gate_outbound_props_b.py
---
# Property tests for send tiers

## Goal
Hypothesis property tests for `classify` and `entry_from_args` in
`src/aiplatform/approval_gate/outbound.py` (spec 11.6, 20.8; decision 238), in a new file
`tests/aiplatform/test_approval_gate_outbound_props_b.py`. Test-only: change no source file.

## How to work
- Read only: run `grep -n "^def \|^class \|^[A-Z_]* = \|^[A-Z_]*:" src/aiplatform/approval_gate/outbound.py`, then
  `sed -n` ONLY `KINDS`, `ALLOWLISTABLE`, `Entry`, `Tier`, `classify` and `entry_from_args`. Do not read anything else.
- Starting point (verbatim):

```python
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.outbound import Entry, OutboundError

ADDRESSES = st.sampled_from(["a@example.org", "b@example.org", "c@example.net", "+14155550100"])
KINDS = st.sampled_from(outbound.KINDS)
PRINCIPALS = st.sampled_from(["owner", "mom", "dad"])


def entry(address: str, principal: str, kinds: frozenset[str]) -> Entry:
    """An allowlist entry."""
    return Entry(address, "Name", "home", principal, kinds)
```
- Every test needs a one-line docstring. Use `@settings(max_examples=300)` on fuzz tests.
  Finish with `ruff format` and `ruff check --fix`.

## Do
Properties:
1. Oracle (write it independently): `classify` is T2 exactly when the kind is in
   `{"reply", "scheduling", "quote_request", "invitation"}`, every recipient has an entry with
   the same principal whose kinds include the kind, and no recipient is flagged. Draw recipients
   as `st.lists(ADDRESSES, min_size=1, max_size=3, unique=True)` put in `to`, entries as a dict
   from a subset of them, and flags as a dict from a subset to `"tenant"`/`"lead"`.
2. T2 always pairs with class `R` and no reasons; T3 with class `C` and at least one reason.
3. Adding a recipient never lowers the tier (T3 stays T3).
4. Moving a recipient from `to` to `bcc` never changes the tier.
5. `notice` and `outreach` are T3 for any entries, even with every kind in every entry.
6. `entry_from_args` refuses any `kinds` list containing `notice`, `outreach` or `other`.

## Do not
Change any file other than the new test file.

## Done when
Every command under `checks` passes.
