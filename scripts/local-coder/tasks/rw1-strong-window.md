---
id: rw1-strong-window
kind: feature
risk: R2
priority: 6
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/inference/arbiter.py
  - src/aiplatform/inference/lock.py
  - tests/aiplatform/test_rw1_strong_window.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw1_strong_window.py tests/aiplatform/test_inference_lock_arbiter.py tests/aiplatform/test_inference_worker_router.py tests/aiplatform/test_inference_engine_service.py tests/aiplatform/test_inference_selector.py
  - ruff check src/aiplatform/inference/arbiter.py src/aiplatform/inference/lock.py tests/aiplatform/test_rw1_strong_window.py
  - ruff format --check src/aiplatform/inference/arbiter.py src/aiplatform/inference/lock.py tests/aiplatform/test_rw1_strong_window.py
  - mypy --follow-imports=silent src/aiplatform/inference/arbiter.py src/aiplatform/inference/lock.py
---
# Model pool: a specialist window loads the strong model

## Goal
Three small changes, so that mode S for REVIEW loads the reviewer model instead of the coder.

1. `src/aiplatform/inference/arbiter.py`, `Arbiter._target`: in mode S the specialist is the family's `strong_model` when the lock names one, else the family's model as today.
2. `src/aiplatform/inference/lock.py`, `kv_bytes`: a model serves a family when it is its `model` or its `strong_model`. Update the docstring to say so. Without this the arbiter counts no KV memory for the reviewer.
3. `Arbiter.enter`: keep `self.state.loaded` true at every moment: discard a name just before the engine unloads it, and add a name just after the engine loaded it. Today a load that fails halfway leaves the old set recorded, so the pool cannot recover. The switch rules, the order of unloads and loads, `history` and the final `ModeState` stay as they are. `state.loaded` must not share a set object with `target`.

## Tests
Create tests/aiplatform/test_rw1_strong_window.py. Build the pool with `from tests.aiplatform.inference_world import make_engine, make_lock`. In that lock CODE and REVIEW both use `coder`, which is not resident. For these tests make it look like the real plan: `lock.assignments[Family.CODE] = Assignment("conv")` and `lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")`, then `Arbiter(lock, engine)` and `start()`. Mode L then holds `{"conv", "embed"}` and a review window holds `{"coder", "embed", "small"}`.
- Mode S for REVIEW holds `{"coder", "embed", "small"}`, and the engine's `loaded` equals it.
- Mode S for a family without a strong model (VISION uses `gemma`) still loads that family's model.
- Back to L: `{"conv", "embed"}`.
- `kv_bytes(lock, "coder")` is the REVIEW context times the per-token bytes when `coder` is only a strong model; it is 0 for a model no family names.
- The engine's `load` raising `MemoryError` for `coder`: `enter(Mode.S, family=Family.REVIEW)` raises, `state.loaded` equals the engine's `loaded` and lacks `coder`; `enter(Mode.L)` then works and both hold `{"conv", "embed"}`.
- The real plan fits: read `config/models.plan.json` and assert with plain arithmetic that the 27B, the embedding model and the fallback, plus 65536 tokens of the 27B's `kv_bytes_per_token` and `PROMPT_CACHE_BYTES`, are under `POOL_BYTES`.

## Read only these
- `sed -n '/    def enter(/,/    def serving_model(/p' src/aiplatform/inference/arbiter.py`
- `sed -n '/    def _target(/,/    def _weights(/p' src/aiplatform/inference/arbiter.py`
- `sed -n '/^def kv_bytes/,/^def check/p' src/aiplatform/inference/lock.py`
- `sed -n 40,115p tests/aiplatform/inference_world.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
