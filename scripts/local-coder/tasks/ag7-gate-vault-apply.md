---
id: ag7-gate-vault-apply
kind: feature
risk: R2
priority: 70
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/approval_gate/server.py
  - src/aiplatform/approval_gate/gate.py
  - tests/aiplatform/test_ag7_gate_vault_apply.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag7_gate_vault_apply.py tests/aiplatform/test_gate_vault_proof.py tests/aiplatform/test_approval_gate_pickup.py tests/aiplatform/test_approval_gate_followups.py
  - ruff check src/aiplatform/approval_gate/server.py src/aiplatform/approval_gate/gate.py tests/aiplatform/test_ag7_gate_vault_apply.py
  - ruff format --check src/aiplatform/approval_gate/server.py src/aiplatform/approval_gate/gate.py tests/aiplatform/test_ag7_gate_vault_apply.py
  - mypy --follow-imports=silent src/aiplatform/approval_gate/server.py src/aiplatform/approval_gate/gate.py
  - pydoclint src/aiplatform/approval_gate/server.py src/aiplatform/approval_gate/gate.py
---
# Approval gate: let the vault service ask for vault.apply, and nothing else

## Goal
An approved Atlas suggestion is applied by the vault service (account `aivault`), so it must raise, collect and spend its own approval. In src/aiplatform/approval_gate/server.py:
1. In `OPS`, add `AIVAULT` to `request_approval`, `collect` and `redeem`. Nothing else in the table changes.
2. Add `VAULT_TOOL = "vault.apply"` after `VIEW_PURPOSES`, with a docstring: "Atlas's approved changes to notes: only the vault service may request or redeem it (spec v2 15.3)."
3. Add `_check_tool(account: str, action: dict[str, Any]) -> None`. It raises `GateError("denied", "That account may not use this tool.")` when `(account == AIVAULT) != (action.get("tool") == VAULT_TOOL)`; and, for `VAULT_TOOL`, `GateError("bad_request", "A vault change is class R and public or internal.")` unless `action.get("class") == "R"` and `action.get("data_class")` is `"public"` or `"internal"`.
4. The handlers of `request_approval` and `redeem` call it before the gate, and the handler of `request_batch` calls it for every action that is a dict. `allow_contact` stays as it is: `aivault` can't call it and the gate checks its tool.
5. `request_approval` passes `hold=acct != AIVAULT`. In src/aiplatform/approval_gate/gate.py `Gate.request_approval` gets a keyword-only parameter `hold: bool = True`; with False, `held_until=None` goes to `self.approvals.request`. Its docstring says: "hold: False for a card the Owner's own tap raised, which quiet hours must not delay (spec v2 15.3)."
`collect` needs no tool check: the gate already gives a token only to the account that asked for the card.

## Tests
Create tests/aiplatform/test_ag7_gate_vault_apply.py with the `world` fixture and `_as` helper copied from tests/aiplatform/test_gate_vault_proof.py. The action is `{"tool": "vault.apply", "args": {"suggestion": "sug-20260102-030405-a1b2c3"}, "workspace": "vault", "data_class": "internal", "class": "R", "task_id": "sug-20260102-030405-a1b2c3"}`.
- The whole path: `aivault` requests, `aiportal` decides without a proof, `aivault` collects; redeeming at once is refused with `held`; after 8 seconds (`world.clock`) it works, and a second time is `used`.
- An action with one changed character in `args` is refused with `changed`.
- `aitools` requesting or redeeming `vault.apply` is `denied`, also inside `request_batch`; `aivault` requesting or redeeming `docs.write` is `denied`.
- Class `C`, class `P` and data class `restricted` are `bad_request`.
- `aitools` can't collect the vault service's card, and `aivault` can't collect one of `aitools` (`not_found`).
- `aivault` is still `denied` for `decide`, `undo`, `pending`, `request_batch`, `allow_contact`, `stop` and `change_setting`.
- With the clock inside quiet hours (22:00 to 06:00), a card of `aivault` has `held_until` None, and one of `aitools` still has a time.
- With the kill switch on, request and redeem are refused with `stopped`.

## Read only these
- `sed -n 24,85p src/aiplatform/approval_gate/server.py`
- `grep -n '"request_approval"\|"redeem"\|"request_batch"\|"collect"' -A3 src/aiplatform/approval_gate/server.py`
- `sed -n '/    def request_approval/,/    def decide/p' src/aiplatform/approval_gate/gate.py`
- `sed -n 1,40p tests/aiplatform/test_gate_vault_proof.py`
- `sed -n 1,30p tests/aiplatform/gate_fixtures.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
