---
id: rw2-worker-switch
kind: feature
risk: R2
priority: 2
steps: 60
minutes: 45
data_class: public
depends_on: [rw2b-safe-switch]
allowed_paths:
  - src/aiplatform/inference/worker.py
  - tests/aiplatform/test_rw2_worker_switch.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw2_worker_switch.py tests/aiplatform/test_rw2b_safe_switch.py tests/aiplatform/test_inference_worker_router.py tests/aiplatform/test_inference_engine_service.py tests/aiplatform/test_inference_selector.py
  - ruff check src/aiplatform/inference/worker.py tests/aiplatform/test_rw2_worker_switch.py
  - ruff format --check src/aiplatform/inference/worker.py tests/aiplatform/test_rw2_worker_switch.py
  - mypy --follow-imports=silent src/aiplatform/inference/worker.py
---
# Model worker: the Owner's message ends a review window

## Goal
Change only src/aiplatform/inference/worker.py. While the reviewer model is loaded, the Owner's usual model is not. An Owner call must bring it back. Add:

`_end_window(self) -> None`, called in `_interactive` after `interactive` was raised and before `_stream`: wait while `switching`; when the arbiter's mode is `Mode.S`, call `self.switch(Mode.L)` with `contextlib.suppress(SwitchRefused)`. When it is refused, the call goes on and the fallback model answers. Do nothing in any other mode.

## Tests
Create tests/aiplatform/test_rw2_worker_switch.py. Build the pool with `from tests.aiplatform.inference_world import make_engine, make_lock`. In that lock CODE and REVIEW both use `coder`, which is not resident. For these tests make it look like the real plan: `lock.assignments[Family.CODE] = Assignment("conv")` and `lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")`, then `Arbiter(lock, engine)` and `start()`. Mode L then holds `{"conv", "embed"}` and a review window holds `{"coder", "embed", "small"}`.
Use `make_engine(delay, coder=MockModel(int(18 * GB), answer_tokens=...))` for slow streams, run them in threads, and join every thread with a timeout. A review call is `Call(Family.REVIEW, "r", 100, priority=Priority.BATCH, model="coder")`. Open the window with `worker.switch(Mode.S, Family.REVIEW)`.
- An Owner call (`Family.CONVERSE`, default priority) during a slow review: the Owner's record has model `conv` and stop reason `finished`; the review's stop reason is `preempted`; the mode is L and `active` is 0.
- Two Owner calls at the same moment during a window: both answer on `conv`.
- `worker.switch` monkeypatched to raise `SwitchRefused` during a window: the Owner call still answers, on the fallback model `small`.
- In mode L an Owner call never calls `switch`.

## Read only these
- `sed -n 18,75p src/aiplatform/inference/worker.py`
- `sed -n '/^class Worker/,/^def _count/p' src/aiplatform/inference/worker.py`
- `sed -n 40,115p tests/aiplatform/inference_world.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
