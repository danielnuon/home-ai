---
id: aw1-aivault-gate-wiring
kind: feature
priority: 32
depends_on: [vs2a-vault-step-up, gt1-gate-vault-proof]
steps: 70
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/aivault/__main__.py
  - tests/aiplatform/test_aivault_main.py
checks:
  - python -m pytest -q tests/aiplatform/test_aivault_main.py
  - ruff check src/aiplatform/aivault/__main__.py tests/aiplatform/test_aivault_main.py
  - ruff format --check src/aiplatform/aivault/__main__.py tests/aiplatform/test_aivault_main.py
  - mypy src/aiplatform/aivault/__main__.py
---
# Vault service start-up: connect the passkey step-up to the gate

## Goal
In `src/aiplatform/aivault/__main__.py`, give `VaultService` a `redeem_view_proof` and a
`killed` that talk to the approval gate. Create `tests/aiplatform/test_aivault_main.py`.

## Read only these
- `cat src/aiplatform/aivault/__main__.py` (about 70 lines).
- `sed -n 1,50p src/aiplatform/approval_gate/client.py` (GateClient, GateRefusedError, DEFAULT_SOCKET).
- `grep -n "VIEW_PURPOSE" src/aiplatform/aivault/service.py`

## Exactly what to add
1. Two module functions:
   - `gate_redeemer(gate: GateClient) -> Callable[[str], bool]`: returns `redeem(proof)` that
     calls `gate.call("redeem_view_proof", purpose=VIEW_PURPOSE, proof=proof)` and returns True;
     on `GateRefusedError` or `OSError` it returns False.
   - `gate_killed(gate: GateClient) -> Callable[[], bool]`: returns `killed()` that calls
     `gate.call("kill_switch")`; True when the answer is a dict whose `"all"` is `True`. On
     `GateRefusedError` or `OSError` it returns **True** (fail closed: no gate, no restricted view).
   Give both a Google-style docstring with Args and Returns.
2. `main` gains `parser.add_argument("--gate-socket", type=Path, default=GATE_SOCKET)` (import
   `DEFAULT_SOCKET as GATE_SOCKET` from the gate client), builds `gate = GateClient(args.gate_socket)`,
   and passes `redeem_view_proof=gate_redeemer(gate), killed=gate_killed(gate)` to `VaultService`.

## Tests to write
Use a fake gate: a class with `call(self, op, **fields)` that records calls and returns or raises
what each test sets. Pass it with `# type: ignore[arg-type]`.
1. The redeemer sends `redeem_view_proof` with `purpose="restricted_view:vault"` and the proof; True.
2. `GateRefusedError("step_up_required", "x")` -> False; `OSError()` -> False.
3. `killed()` is True for `{"all": True}`, False for `{"all": False}` and for `{}`.
4. `killed()` is True when the gate raises `GateRefusedError` or `OSError`.
Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.
