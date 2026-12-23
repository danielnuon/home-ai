---
id: rw2b-safe-switch
kind: feature
risk: R2
priority: 2
steps: 80
minutes: 60
data_class: public
depends_on: [rw2a-worker-claim]
allowed_paths:
  - src/aiplatform/inference/worker.py
  - tests/aiplatform/test_rw2b_safe_switch.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw2b_safe_switch.py tests/aiplatform/test_rw2a_worker_claim.py tests/aiplatform/test_inference_worker_router.py tests/aiplatform/test_inference_engine_service.py tests/aiplatform/test_inference_selector.py
  - ruff check src/aiplatform/inference/worker.py tests/aiplatform/test_rw2b_safe_switch.py
  - ruff format --check src/aiplatform/inference/worker.py tests/aiplatform/test_rw2b_safe_switch.py
  - mypy --follow-imports=silent src/aiplatform/inference/worker.py
---
# Model worker: switch modes without unloading a model in use

## Goal
Change only src/aiplatform/inference/worker.py. Today nothing stops a mode switch from unloading a model that is generating. Add one safe way to switch. `self.switching` and `_claim` are there already.

1. `SWITCH_WAIT_S = 120.0`, with a docstring: how long a switch waits for running calls to stop.
2. `Worker.switch(self, mode: Mode, family: Family | None = None, wait_s: float = SWITCH_WAIT_S) -> None`:
   - Under `self.cond`: raise `SwitchRefused("a mode switch is already running")` when `switching`; when `mode` is not `Mode.L` and `self.active + self.interactive` is above 0, raise `SwitchRefused("a call is running")`. Then set `switching`, `notify_all()`, and wait with `cond.wait_for(lambda: not self.active, wait_s)`.
   - Outside the lock: when calls did not stop, raise `SwitchRefused("a running call did not stop")` and leave the pool alone. Otherwise `self.arbiter.enter(mode, family=family)`. When that raises anything but `SwitchRefused`, call `self.arbiter.enter(Mode.L)` and re-raise the first error.
   - Always, in `finally`: under the lock clear `switching` and `notify_all()`.
3. `_interrupted`: the pause for Owner chat also ends when `switching`; after the `cancelled` check, a call that is not `INTERACTIVE` returns `"preempted"` while `switching`.

Do not hold `self.cond` while calling `arbiter.enter`: loading takes seconds and streams need the lock to stop.

## Tests
Create tests/aiplatform/test_rw2b_safe_switch.py. Build the pool with `from tests.aiplatform.inference_world import make_engine, make_lock`. In that lock CODE and REVIEW both use `coder`, which is not resident. For these tests make it look like the real plan: `lock.assignments[Family.CODE] = Assignment("conv")` and `lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")`, then `Arbiter(lock, engine)` and `start()`. Mode L then holds `{"conv", "embed"}` and a review window holds `{"coder", "embed", "small"}`.
Use `make_engine(delay, coder=MockModel(int(18 * GB), answer_tokens=...))` for slow streams, run them in threads, and join every thread with a timeout. A review call is `Call(Family.REVIEW, "r", 100, priority=Priority.BATCH, model="coder")`.
- S then a review call: its record's model is `coder`; a CODE call raises `NotLoaded`. Back to L: the review call raises `NotLoaded`.
- `switch(Mode.L)` during a slow review: the review's stop reason is `preempted`, the mode is L and `active` is 0.
- `switch(Mode.S, Family.REVIEW)` while a call runs raises `SwitchRefused`, and the call finishes normally.
- A load that raises `MemoryError` for `coder`: `switch` raises it, the mode is L, the engine holds `conv` and `embed`, and `switching` is False.
- A stream that never stops within `wait_s=0.05` (raise `worker.active` by hand): `SwitchRefused`, the mode is unchanged, `switching` is False.
- A second switch while one runs (set `worker.switching = True` by hand) raises `SwitchRefused` and does not clear the flag.

## Read only these
- `sed -n 18,75p src/aiplatform/inference/worker.py`
- `sed -n '/^class Worker/,/^def _count/p' src/aiplatform/inference/worker.py`
- `sed -n 40,115p tests/aiplatform/inference_world.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
