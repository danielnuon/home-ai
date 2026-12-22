---
id: rt4t-scrub-tool-keys
kind: tests
risk: R0
priority: 3
steps: 40
minutes: 30
data_class: public
depends_on: [rt2t-scrub-tools]
allowed_paths:
  - tests/aiplatform/test_router_tool_recheck.py
checks:
  - python -m pytest --collect-only -q tests/aiplatform/test_router_tool_recheck.py
  - grep -q 'tester@mailbox.test' tests/aiplatform/test_router_tool_recheck.py
  - '! grep -q "example\.org" tests/aiplatform/test_router_tool_recheck.py'
  - grep -q 'def test_email_only_as_property_key' tests/aiplatform/test_router_tool_recheck.py
  - ruff check tests/aiplatform/test_router_tool_recheck.py
  - ruff format --check tests/aiplatform/test_router_tool_recheck.py
---
# Plant a flagged address, and one only as a dictionary key

## Goal
Edit tests/aiplatform/test_router_tool_recheck.py, which already exists on this branch.

1. Set `EMAIL = "tester@mailbox.test"`. The scrubber deliberately allows the `example.*` domains, so the current address never triggers rule 5.
2. Add one test, `test_email_only_as_property_key`. It is like the existing parameter-name test, but the email appears ONLY as a key inside `"parameters": {"type": "object", "properties": {EMAIL: {"type": "string"}}}`. The tool's name and description are clean words, and the message is a clean sentence. Use the same request (`CloudContext(True, False, True, True, True)`). Expect `cloud_refused_rule == 5`, a local serve, and the email absent from `repr(ledger.calls())`.

Do not change other assertions. The router change that makes these pass is reviewed separately, so pytest may still fail on this branch. Only the listed checks must pass.

## Read only these
- `sed -n 1,60p tests/aiplatform/test_router_tool_recheck.py`
- `sed -n 100,145p tests/aiplatform/test_router_tool_recheck.py`

## Boundaries
Only the listed path. No new packages, no network, no private data: use only made-up values.

## Done when
Every check above passes in /work. Then submit.
