---
id: vs2a-vault-step-up
kind: feature
priority: 30
steps: 80
minutes: 35
data_class: public
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_aivault_step_up.py
checks:
  - python -m pytest -q tests/aiplatform/test_aivault_step_up.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_aivault_step_up.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_aivault_step_up.py
  - mypy src/aiplatform/aivault/service.py
---
# Vault service: write `VaultService.stepped_up`

## Goal
Write the body of `stepped_up` in `src/aiplatform/aivault/service.py` exactly as its docstring
says (five numbered steps, all under `self._grant_lock`). Change nothing else in that file except
deleting the `_ = proof` line and the `_not_written(...)` call inside `stepped_up`. Keep the
`_not_written` function itself. Create `tests/aiplatform/test_aivault_step_up.py` with about 8 tests.

## Read only these
- `sed -n 160,300p src/aiplatform/aivault/service.py` (constants, the class fields and `stepped_up`).

## Rules
- Do not change any docstring, signature, constant, field or other method. The module is pinned.
- Step 4: wrap only the `self.redeem_view_proof(proof)` call in `try: ... except Exception:` and
  return False from the `except`. Add `# noqa: BLE001` only if ruff asks for it.
- Use `self.clock()` for every time read; never `time.monotonic()` directly.

## Tests to write
Make the service with `VaultService(tmp_path, 1, 2, redeem_view_proof=..., killed=..., clock=...)`
(no vault folders are needed: `stepped_up` reads no files). Use a list `now = [100.0]` and
`clock=lambda: now[0]`; a redeemer that records proofs and returns a set answer.
1. No grant, `proof=None` -> False, and the redeemer is not called.
2. `proof=""` and `proof=123` -> False without calling the redeemer.
3. A good proof -> True; the redeemer got that proof once.
4. Right after, `stepped_up(None)` -> True without calling the redeemer again.
5. At `now[0] = 100.0 + VIEW_GRANT_S` the grant has ended: `stepped_up(None)` -> False.
6. A redeemer that returns False -> False, and no grant starts.
7. A redeemer that raises `RuntimeError` -> False (no exception escapes).
8. With a live grant, `killed=lambda: True` -> False, and after the kill switch is off again
   `stepped_up(None)` is still False (the grant was cleared).
9. `redeem_view_proof=None` and a proof -> False.
Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.
