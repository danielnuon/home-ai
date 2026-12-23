---
id: rw3-window-request
kind: feature
risk: R2
priority: 6
steps: 80
minutes: 55
data_class: public
depends_on: [rw2-worker-switch]
allowed_paths:
  - src/aiplatform/inference/service.py
  - tests/aiplatform/test_rw3_window_request.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw3_window_request.py tests/aiplatform/test_inference_engine_service.py
  - ruff check src/aiplatform/inference/service.py tests/aiplatform/test_rw3_window_request.py
  - ruff format --check src/aiplatform/inference/service.py tests/aiplatform/test_rw3_window_request.py
  - mypy --follow-imports=silent src/aiplatform/inference/service.py
---
# Model worker: a request that opens and closes the review window

## Goal
Change only src/aiplatform/inference/service.py. Add `POST /v1/mode` on the worker's loopback port, behind the same token check as every other request. It can open the review window or close it, and nothing else. The worker closes the window by itself at its deadline, so a crashed queue can never leave the normal model unloaded.

1. `MAX_WINDOW_MINUTES = 360` and `RETRY_CLOSE_S = 60.0`, with docstrings.
2. `WorkerService`:
   - `window_timer: threading.Timer | None`, set to None in `__init__`.
   - `open_window(self, minutes: object) -> None`: `ValueError` unless `type(minutes) is int` (so not `True`) and it is 1 to `MAX_WINDOW_MINUTES`; `SwitchRefused("a window opens only from mode L")` in any other mode; then `self.worker.switch(Mode.S, Family.REVIEW)` and arm the timer.
   - `close_window(self) -> None`: does nothing unless the mode is `Mode.S`; otherwise `self.worker.switch(Mode.L)`. On any exception, log it, arm the timer again with `RETRY_CLOSE_S`, and re-raise.
   - `_arm(self, seconds)`: under `self.guard`, cancel the old timer and start a new daemon `threading.Timer` that closes the window; errors in the timer's thread are already logged, so suppress them there.
3. `_Handler.do_POST`: accept `/v1/mode` in the path check, and after the body is parsed handle it before `call_from_json`. The body `{"mode": "S", "family": "REVIEW", "minutes": <n>}` opens the window, `{"mode": "L"}` closes it, and any other keys or values are a 400 `bad_request`. Compare the whole key set, so an extra key is refused. Success answers 200 with `service.status()`; `SwitchRefused` answers 409 `{"error": "refused", "message": ...}`; any other exception answers 500 `{"error": "engine_error", "message": <the exception's class name>}`. A body that is not an object is a 400, as today.
4. Name the new request in the module docstring: only the queue calls it, with the token it already holds; the coding sandbox never has that token.

## Tests
Create tests/aiplatform/test_rw3_window_request.py. Build the pool with `from tests.aiplatform.inference_world import make_engine, make_lock`. In that lock CODE and REVIEW both use `coder`, which is not resident. For these tests make it look like the real plan: `lock.assignments[Family.CODE] = Assignment("conv")` and `lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")`, then `Arbiter(lock, engine)` and `start()`. Mode L then holds `{"conv", "embed"}` and a review window holds `{"coder", "embed", "small"}`. Then `Worker(arbiter)`, `WorkerService(worker, "t" * 40)` and `serve(service, 0)`; the port is `server.server_address[1]`. Shut the server down in a fixture.
- A wrong token: 401 and the mode stays L.
- Open for 5 minutes: 200, `mode` "S", `coder` in `loaded`. Opening again: 409. Closing: 200 and "L". Closing again: 200.
- Parametrized, each 400 with the mode still L: mode "B", mode "I", mode "S" for CODE, no minutes, minutes 0, 361, `true`, "5" and 5.0, an extra key, a JSON list.
- The timer closes the window: open it, call `service._arm(0.05)`, and poll for mode L for at most 5 seconds.
- A close that fails (monkeypatch `worker.switch` to raise `SwitchRefused` once): 409, a new timer is armed; with `RETRY_CLOSE_S` patched to 0.05 the mode becomes L.
- An engine error while opening (monkeypatch `worker.switch` to raise `MemoryError("made-up detail")`): 500, and the answer does not contain the detail.
- `/v1/run` and `/v1/cancel` still work: the existing tests cover them.

## Read only these
- `sed -n 1,45p src/aiplatform/inference/service.py`
- `sed -n '/^class WorkerService/,/^class _Server/p' src/aiplatform/inference/service.py`
- `sed -n 40,115p tests/aiplatform/inference_world.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
