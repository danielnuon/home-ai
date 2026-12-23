---
id: rw2a-worker-claim
kind: feature
risk: R2
priority: 2
steps: 80
minutes: 60
data_class: public
depends_on: [rw1-strong-window]
allowed_paths:
  - src/aiplatform/inference/worker.py
  - tests/aiplatform/test_rw2a_worker_claim.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw2a_worker_claim.py tests/aiplatform/test_inference_worker_router.py tests/aiplatform/test_inference_engine_service.py tests/aiplatform/test_inference_selector.py
  - ruff check src/aiplatform/inference/worker.py tests/aiplatform/test_rw2a_worker_claim.py
  - ruff format --check src/aiplatform/inference/worker.py tests/aiplatform/test_rw2a_worker_claim.py
  - mypy --follow-imports=silent src/aiplatform/inference/worker.py
---
# Model worker: look up the model and count the call in one step

## Goal
Change only src/aiplatform/inference/worker.py. A later task lets the worker switch models. First make sure that a call can never pick a model and then lose it before the call is counted.

1. `Worker.__init__`: `self.switching = False`, with a comment: true while a mode switch waits or runs. Nothing sets it yet.
2. Move the model lookup from `_attempt` to a new `_claim(self, call) -> tuple[str, int]`: under `self.cond`, wait while `switching`, then find the model exactly as `_attempt` does today (raising `NotLoaded` as today), add 1 to `active`, and return the model and `active`. Lookup and count happen under one lock, so a switch can never slip between them. `_attempt`, `_interactive` and `_stream` lose their `model` parameter; `_stream` starts with `model, streams = self._claim(call)`. Every line after the claim is inside the `try` whose `finally` subtracts 1 from `active` and now also calls `notify_all()`.

Without a switch, every call behaves exactly as today.

## Tests
Create tests/aiplatform/test_rw2a_worker_claim.py. Build the pool with `from tests.aiplatform.inference_world import make_engine, make_lock`. In that lock CODE and REVIEW both use `coder`, which is not resident. For these tests make it look like the real plan: `lock.assignments[Family.CODE] = Assignment("conv")` and `lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")`, then `Arbiter(lock, engine)` and `start()`. Mode L then holds `{"conv", "embed"}` and a review window holds `{"coder", "embed", "small"}`.
Make the worker with `Worker(arbiter)`. Join every thread with a timeout.
- `worker._claim(Call(Family.CONVERSE, "r", 100))` gives `("conv", 1)`, and `active` is 1.
- A family whose model is not loaded raises `NotLoaded`, and `active` stays 0.
- With `switching` True, a `_claim` in a thread waits. After `switching` is cleared under `worker.cond` with `notify_all()`, it returns.
- After a normal call, and after one whose engine stream raises, `active` is 0.
- A thread waiting with `worker.cond.wait_for(lambda: not worker.active, 5)` wakes up when a running call ends.

## Read only these
- `sed -n 18,75p src/aiplatform/inference/worker.py`
- `sed -n '/^class Worker/,/^def _count/p' src/aiplatform/inference/worker.py`
- `sed -n 40,115p tests/aiplatform/inference_world.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
