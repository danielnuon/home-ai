---
id: mb4-service-batch-flags
kind: feature
priority: 23
steps: 40
minutes: 20
data_class: public
depends_on: [mb3-engine-batch-path]
allowed_paths:
  - src/aiplatform/inference/service.py
  - tests/aiplatform/test_service_batch_flags.py
checks:
  - python -m pytest -q tests/aiplatform/test_service_batch_flags.py tests/aiplatform/test_inference_engine_service.py
  - ruff check src/aiplatform/inference/service.py tests/aiplatform/test_service_batch_flags.py
  - ruff format --check src/aiplatform/inference/service.py tests/aiplatform/test_service_batch_flags.py
---
# MLX worker service: `--batch-decode` and `--batch-streams` flags

## Goal
R-64. The 2/3/4-agent measurement needs to switch batched decode on and set the worker's stream
count without editing `models.lock`. Add two flags to the worker service. Defaults keep today's
behaviour. Create the new file `tests/aiplatform/test_service_batch_flags.py` with 4 tests.

## Read only these
- `sed -n 238,272p src/aiplatform/inference/service.py` (`build_worker`, `main`).

## Do
1. `build_worker(lock, engine, streams=None)`: pass
   `batch_streams=streams or lock.plan.batch_streams` to `Worker`. Docstring:
   `"""The arbiter in mode L on ``engine``, and the worker over it; ``streams`` overrides the plan's batch stream count (R-64)."""`
   (wrap to 100 columns).
2. In `main`, add
   ```python
   parser.add_argument(
       "--batch-decode", action="store_true", help="decode concurrent streams in one batch (R-64)"
   )
   parser.add_argument(
       "--batch-streams",
       type=int,
       default=None,
       help="batch streams at once; default: the lock's plan",
   )
   ```
   build the engine with `MlxLmEngine({...}, batch=args.batch_decode)` and the worker with
   `build_worker(lock, engine, args.batch_streams)`. Log the two values on the existing
   `log.info` line: `"mode %s, loaded %s, batch decode %s, streams %s"`.
3. Run `ruff format` on both files.

## Tests (monkeypatch, no real engine)
```python
from types import SimpleNamespace
from typing import Any

import pytest

from aiplatform.inference import service


class DummyArbiter:
    """Stands in for the arbiter: start does nothing."""

    def __init__(self, lock: Any, engine: Any, settings: Any) -> None:
        """Keep nothing."""

    def start(self) -> None:
        """Nothing to start."""


def made(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Patch the arbiter and the worker; returns the worker calls."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(service, "Arbiter", DummyArbiter)
    monkeypatch.setattr(service, "Worker", lambda arbiter, **kw: calls.append(kw) or kw)
    return calls


LOCK = SimpleNamespace(plan=SimpleNamespace(batch_streams=2))
```
1. `build_worker(LOCK, object())` passes `batch_streams=2`.
2. `build_worker(LOCK, object(), 4)` passes `batch_streams=4`.
3. `main([...])` with `--batch-decode --batch-streams 3`: patch `service.lockfile.load` to return
   a `SimpleNamespace(plan=..., catalog={})`, `service.MlxLmEngine` to a recorder of its
   kwargs, `service.build_worker` to a recorder that returns an object with
   `arbiter=SimpleNamespace(mode="L", state=SimpleNamespace(loaded=set()))`,
   `service.WorkerService` to a lambda, and `service._Server` to a class whose
   `serve_forever` returns at once. Pass `--token-file` a `tmp_path` file holding `"t"`.
   Check the engine got `batch=True` and `build_worker` got `3`.
4. The same `main` without the flags: `batch=False` and `None`.

Give every test a one-line docstring and `-> None`.

## Do not
Change anything else in `service.py` or other files.

## Done when
Every command under `checks` passes.
