---
id: o4a-normalize-props
kind: fix
priority: 45
replaces: [o4-send-tier-properties]
allowed_paths:
  - tests/aiplatform/test_approval_gate_outbound_props_a.py
checks:
  - python -m pytest -q tests/aiplatform/test_approval_gate_outbound_props_a.py
  - ruff check tests/aiplatform/test_approval_gate_outbound_props_a.py
  - ruff format --check tests/aiplatform/test_approval_gate_outbound_props_a.py
---
# Property tests for address normalization and recipients

## Goal
Hypothesis property tests for `normalize` and `recipients` in
`src/aiplatform/approval_gate/outbound.py` (spec 11.6, 20.8; decision 238), in a new file
`tests/aiplatform/test_approval_gate_outbound_props_a.py`. Test-only: change no source file.

## How to work
- Read only: run `grep -n "^def \|^[A-Z_]* = \|^[A-Z_]*:" src/aiplatform/approval_gate/outbound.py`, then
  `sed -n` ONLY `normalize` and `recipients` (about 60 lines). Do not read anything else.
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
1. `normalize` of any `st.text()` returns None or a string `s` with `normalize(s) == s`
   (idempotent) and `s.isascii()`, and never raises.
2. `normalize` never returns a value containing whitespace, `<`, `>`, `,`, `;` or `"`.
3. `recipients("mail.send", args)` for any `st.dictionaries(st.sampled_from(["to", "cc", "bcc",
   "kind"]), st.lists(st.text(), max_size=3))` returns a tuple or raises `OutboundError`, nothing else.

## Edge cases
Duplicate recipients across `to` and `cc` count once (`recipients` returns each once).

## Do not
Change any file other than the new test file.

## Done when
Every command under `checks` passes.
