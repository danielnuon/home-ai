---
id: rfb1-relay-step-up
kind: test
risk: R1
priority: 66
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - tests/aiplatform/test_rfb1_relay_step_up.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfb1_relay_step_up.py
  - ruff check tests/aiplatform/test_rfb1_relay_step_up.py
  - ruff format --check tests/aiplatform/test_rfb1_relay_step_up.py
---
# Browser relay: turning it on needs a passkey

## Goal
Tests only. `browser.session_relay` is off by default, and spec v2 14 says turning it on is a passkey step-up. Prove that for the real settings path and change no code. If a test shows the rule does not hold, leave that test failing and say so in the hand-in. The queue then blocks this task, which is the wanted signal, and the reviewer reads its log: the fix is security work for a frontier session.

## Tests
Create tests/aiplatform/test_rfb1_relay_step_up.py.
- config/settings.defaults.yaml has the setting as a switch, default "off", with `on_is_loosening` true.
- In the gate's settings store, a change to "on" without a step-up is refused and the value stays "off"; with a valid step-up it is accepted; a used step-up does not work twice; "off" again needs none.
- Through Brain's settings route on the mock backends: "on" without a step-up gets the same answer as the loosening switches already tested in tests/control_center/test_gate_routes.py.
- With the setting "off", `browser_relay.check` denies reading a listed site.

## Read only these
- `grep -n 'def test\|step_up\|loosen' tests/aiplatform/test_approval_gate_settings.py | head -50`
- `sed -n 1,60p tests/aiplatform/test_approval_gate_settings.py`
- `grep -n 'step_up\|settings/' tests/control_center/test_gate_routes.py | head -20`
- `sed -n '/^def check/,$p' src/aiplatform/tool_server/browser_relay.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
