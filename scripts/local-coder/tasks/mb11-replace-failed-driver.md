---
id: mb11-replace-failed-driver
kind: fix
risk: R1
priority: 20
steps: 70
minutes: 40
data_class: public
depends_on: [mb10-stream-limits]
allowed_paths:
  - src/aiplatform/inference/mlx_engine.py
  - tests/aiplatform/test_mlx_engine_batch.py
checks:
  - python -m pytest -q tests/aiplatform/test_mlx_engine_batch.py tests/aiplatform/test_batch_steps.py tests/aiplatform/test_batch_stream_bounds.py tests/aiplatform/test_service_batch_flags.py tests/aiplatform/test_inference_engine_service.py
  - ruff check src/aiplatform/inference/mlx_engine.py tests/aiplatform/test_mlx_engine_batch.py
  - ruff format --check src/aiplatform/inference/mlx_engine.py tests/aiplatform/test_mlx_engine_batch.py
  - mypy --follow-imports=silent src/aiplatform/inference/mlx_engine.py
  - pydoclint src/aiplatform/inference/mlx_engine.py
---
# Batched decode: start a fresh batch after a failed one

## Finding
When the batch generator's `next()` raises (for example MemoryError), `BatchDriver.step` keeps the exception in `driver.error` and marks every stream done. `MlxLmEngine._batched` then keeps using that driver. The failed sequences are still inside the generator, because `BatchDriver.close` skips `remove` for a done stream, so the next chat decodes next to dead sequences and can fail too. One failure must not outlive its batch.

## Goal
1. In `_batched` in src/aiplatform/inference/mlx_engine.py, before the `if loaded.driver is None` line, add: when `loaded.driver` is not None and `loaded.driver.error` is not None, take the driver out (`failed, loaded.driver = loaded.driver, None`), then call `failed.gen.close()` inside `with contextlib.suppress(Exception):`. A comment says why: the failed sequences are still in that generator. The existing line then makes a new driver. Import `contextlib` if it is not imported. Do not change src/aiplatform/inference/mlx_batch.py.
2. In tests/aiplatform/test_mlx_engine_batch.py add tests that use `setup_engine` and `chat`. In them, `lm.batch_generator` is replaced with a function that returns a new `Gen` (from tests.aiplatform.test_batch_steps) on each call and keeps them in a list. Every `Gen` gets the script `[(104, None), (105, None), (0, "stop")]` and a `close` that counts its calls.
   - The first generator's `next` raises `MemoryError("oom")`. The first chat raises MemoryError. The second chat's text is `"hi"`, two generators were made, and the first one's `close` was called once.
   - The same, but the first generator's `close` raises RuntimeError. The second chat still gives `"hi"`.
   - No failure: two chats use one generator, and `close` is never called. Give this generator two scripts, one per chat, because uid counting restarts when no sequence is live: refill `gen.scripts` between the chats as `test_batch_generator_reuse` does.

## Read only these
- `sed -n 1,40p src/aiplatform/inference/mlx_engine.py`
- `sed -n '/def _batched(/,/def _prompt_ids(/p' src/aiplatform/inference/mlx_engine.py`
- `sed -n 1,115p tests/aiplatform/test_mlx_engine_batch.py`
- `sed -n 1,45p tests/aiplatform/test_batch_steps.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
