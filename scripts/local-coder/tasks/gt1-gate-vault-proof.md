---
id: gt1-gate-vault-proof
kind: feature
priority: 30
steps: 70
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/approval_gate/server.py
  - tests/aiplatform/test_gate_vault_proof.py
checks:
  - python -m pytest -q tests/aiplatform/test_gate_vault_proof.py tests/aiplatform/test_finance_view_step_up.py tests/aiplatform/test_approval_gate_approvals.py
  - ruff check src/aiplatform/approval_gate/server.py tests/aiplatform/test_gate_vault_proof.py
  - ruff format --check src/aiplatform/approval_gate/server.py tests/aiplatform/test_gate_vault_proof.py
  - mypy src/aiplatform/approval_gate/server.py
---
# Approval gate: let the vault service spend vault view proofs only

## Goal
The vault service (account `aivault`) spends the Owner's passkey proof for restricted vault
notes, as the scheduler (root) already does for Finance. Make these four edits in
`src/aiplatform/approval_gate/server.py` and nothing else, then create
`tests/aiplatform/test_gate_vault_proof.py` with about 6 tests.

## Read only these
- `sed -n 20,110p src/aiplatform/approval_gate/server.py` (accounts, OPS, VIEW_PURPOSES,
  `_redeem_view_proof`).
- `grep -n '"redeem_view_proof"' src/aiplatform/approval_gate/server.py`
- `sed -n 1,60p tests/aiplatform/test_finance_view_step_up.py` (the `world` fixture and `_as`).

## Exactly what to change
1. `PORTAL, TOOLS, ROOT = ...` gains a fourth name: add a line `AIVAULT = "aivault"` below it.
2. In `OPS`: `"kill_switch"` becomes `frozenset({PORTAL, TOOLS, ROOT, AIVAULT})` and
   `"redeem_view_proof"` becomes `frozenset({ROOT, AIVAULT})`. No other op changes.
3. `VIEW_PURPOSES` gains `"restricted_view:vault"`; update its docstring line to name the vault.
4. `_redeem_view_proof(gate, request)` becomes `_redeem_view_proof(gate, request, account)`:
   after the purpose check, if `account == AIVAULT and purpose != "restricted_view:vault"`,
   raise `GateError("denied", "The vault service may spend only vault view proofs.")`. Add
   `account: The caller's account.` to its Args. In the dispatch table entry for
   `"redeem_view_proof"`, pass `acct` as the third argument.

## Tests to write
Reuse the fixture pattern from `test_finance_view_step_up.py` (copy `world` and `_as`).
1. `aivault` redeems `restricted_view:vault` with a real proof: `{"ok": True, "result": None}`.
2. The same proof again is refused (`step_up_required`): proofs are single use.
3. `aivault` with `restricted_view:finance` is refused with `error == "denied"`.
4. `aivault` with `restricted_write:finance_import` is refused with `denied`.
5. `aiportal` and `aitools` still can't redeem `restricted_view:vault` (`denied`).
6. `aivault` may call `kill_switch`; it may not call `settings` or `decide` (`denied`).
Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.
