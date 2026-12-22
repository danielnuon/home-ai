---
id: rt5t-scrub-numbers
kind: tests
risk: R0
priority: 6
steps: 40
minutes: 30
data_class: public
gates: [done:rt4t-scrub-tool-keys]
allowed_paths:
  - tests/aiplatform/test_router_tool_recheck.py
checks:
  - python -m pytest -q tests/aiplatform/test_router_tool_recheck.py tests/aiplatform/test_router_prompt_recheck.py
  - grep -q 'def test_card_number_as_json_number' tests/aiplatform/test_router_tool_recheck.py
  - grep -q 'Iterator\[Ledger\]' tests/aiplatform/test_router_tool_recheck.py
  - ruff check tests/aiplatform/test_router_tool_recheck.py
  - ruff format --check tests/aiplatform/test_router_tool_recheck.py
---
# Catch a card number sent as a JSON number

## Goal
Edit tests/aiplatform/test_router_tool_recheck.py. Make two changes.

1. The `ledger` fixture yields, so annotate its return type as `Iterator[Ledger]`. Import `Iterator` from `collections.abc`.
2. Add `test_card_number_as_json_number`. Use one clean user message. Use one tool whose parameters schema has `"properties": {"card": {"type": "integer", "default": 4111111111111111}}`. That is the well-known test card number, and it must be a Python int, not a string. Use the same request as the other tests (`CloudContext(True, False, True, True, True)`). Expect `ledger.calls()[-1]["cloud_refused_rule"] == 5` and `"local_or_cloud" == "local"`. Add a second case where the default is the bool `True`, with clean words elsewhere, and expect rule `None`.

All tests in both files must pass. Do not change other tests.

## Read only these
- `sed -n 1,60p tests/aiplatform/test_router_tool_recheck.py`
- `sed -n '/^def _strings/,/^def payload_clear/p' src/aiplatform/inference/router.py`

## Boundaries
Only the listed path. No new packages, no network. Use only made-up values; 4111111111111111 is a public test number.

## Done when
Every check above passes in /work. Then submit.
