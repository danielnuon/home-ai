---
id: rw3a-window-service
kind: feature
risk: R2
priority: 2
steps: 70
minutes: 50
data_class: public
depends_on: [rw2-worker-switch]
allowed_paths:
  - src/aiplatform/inference/service.py
  - tests/aiplatform/test_rw3a_window_service.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw3a_window_service.py tests/aiplatform/test_inference_engine_service.py
  - ruff check src/aiplatform/inference/service.py tests/aiplatform/test_rw3a_window_service.py
  - ruff format --check src/aiplatform/inference/service.py tests/aiplatform/test_rw3a_window_service.py
  - mypy --follow-imports=silent src/aiplatform/inference/service.py
---
# Model worker: open and close the review window, with a deadline

## Goal
Change only src/aiplatform/inference/service.py. Add the methods that open and close the review window. The worker closes the window by itself at its deadline, so a crashed queue can never leave the normal model unloaded. No request reaches them yet.

1. `MAX_WINDOW_MINUTES = 360` and `RETRY_CLOSE_S = 60.0`, with docstrings.
2. `WorkerService`:
   - `window_timer: threading.Timer | None`, set to None in `__init__`.
   - `open_window(self, minutes: object) -> None`: `ValueError` unless `type(minutes) is int` (so not `True`) and it is 1 to `MAX_WINDOW_MINUTES`; `SwitchRefused("a window opens only from mode L")` in any other mode; then `self.worker.switch(Mode.S, Family.REVIEW)` and arm the timer.
   - `close_window(self) -> None`: does nothing unless the mode is `Mode.S`; otherwise `self.worker.switch(Mode.L)`. On any exception, log it, arm the timer again with `RETRY_CLOSE_S`, and re-raise.
   - `_arm(self, seconds)`: under `self.guard`, cancel the old timer and start a new daemon `threading.Timer` that closes the window; errors in the timer's thread are already logged, so suppress them there.

## Tests
Create tests/aiplatform/test_rw3a_window_service.py. Build the pool with `from tests.aiplatform.inference_world import make_engine, make_lock`. In that lock CODE and REVIEW both use `coder`, which is not resident. For these tests make it look like the real plan: `lock.assignments[Family.CODE] = Assignment("conv")` and `lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")`, then `Arbiter(lock, engine)` and `start()`. Mode L then holds `{"conv", "embed"}` and a review window holds `{"coder", "embed", "small"}`. Then `Worker(arbiter)`, `WorkerService(worker, "t" * 40)`. Cancel `service.window_timer` in a fixture.
- `open_window(5)`: mode S and `coder` loaded. Again: `SwitchRefused`. `close_window()`: mode L. Again: nothing happens.
- Parametrized, each `ValueError` with the mode still L: 0, 361, True, "5", 5.0, None.
- The timer closes the window: open it, call `service._arm(0.05)`, and poll for mode L for at most 5 seconds.
- A close that fails (monkeypatch `worker.switch` to raise `SwitchRefused` once): it is raised again and a new timer is armed; with `RETRY_CLOSE_S` patched to 0.05 the mode becomes L.
- Arming twice cancels the first timer.

## Read only these
- `sed -n 1,45p src/aiplatform/inference/service.py`
- `sed -n '/^class WorkerService/,/^class _Server/p' src/aiplatform/inference/service.py`
- `sed -n 40,115p tests/aiplatform/inference_world.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
