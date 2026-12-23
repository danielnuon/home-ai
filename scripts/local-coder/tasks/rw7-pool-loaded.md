---
id: rw7-pool-loaded
kind: feature
risk: R1
priority: 8
steps: 40
minutes: 25
data_class: public
allowed_paths:
  - src/control_center/backends/engine/status.py
  - tests/control_center/test_rw7_pool_loaded.py
checks:
  - python -m pytest -q tests/control_center/test_rw7_pool_loaded.py tests/control_center/test_engine_chat.py
  - ruff check src/control_center/backends/engine/status.py tests/control_center/test_rw7_pool_loaded.py
  - ruff format --check src/control_center/backends/engine/status.py tests/control_center/test_rw7_pool_loaded.py
---
# Brain: the System page lists the models that are loaded

## Goal
In src/control_center/backends/engine/status.py, `EngineStatus.pool_state` lists `lock.resident_set` as loaded whatever the mode. During a review window that is wrong. Return `sorted(arbiter.state.loaded)` instead, read `arbiter.state` once so mode and models belong together, and correct the docstring's first line. Change nothing else.

## Tests
Create tests/control_center/test_rw7_pool_loaded.py. Read how tests/control_center/test_engine_chat.py builds `EngineStatus` near its `pool_state()` call and do the same.
- In mode L the list equals the loaded set, sorted.
- With the arbiter's `state` replaced by `ModeState(Mode.S, {"b-model", "a-model"})`: mode "S", label "Mode S", loaded `["a-model", "b-model"]`.

## Read only these
- `sed -n 1,45p src/control_center/backends/engine/status.py`
- `sed -n 245,285p tests/control_center/test_engine_chat.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
