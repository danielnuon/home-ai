---
id: rfg3-worker-images
kind: feature
risk: R1
priority: 66
steps: 85
minutes: 55
data_class: public
gates: [done:rw3-window-request]
allowed_paths:
  - src/aiplatform/inference/image_service.py
  - src/aiplatform/inference/service.py
  - tests/aiplatform/test_rfg3_worker_images.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfg3_worker_images.py tests/aiplatform/test_inference_engine_service.py
  - ruff check src/aiplatform/inference/image_service.py src/aiplatform/inference/service.py tests/aiplatform/test_rfg3_worker_images.py
  - ruff format --check src/aiplatform/inference/image_service.py src/aiplatform/inference/service.py tests/aiplatform/test_rfg3_worker_images.py
  - mypy --follow-imports=silent src/aiplatform/inference/image_service.py src/aiplatform/inference/service.py
  - pydoclint src/aiplatform/inference/image_service.py src/aiplatform/inference/service.py
---
# Images: the model worker takes and lists image jobs

## Goal
The model worker owns the memory pool, so it also keeps the image queue. Add its token-protected endpoints; nothing renders yet.
1. Create src/aiplatform/inference/image_service.py with `class ImageDesk`. `__init__(self, db: Path, clock: Callable[[], float])` opens SQLite (`check_same_thread=False`, `isolation_level=None`), builds an `ImageQueue` and calls `requeue_running()` once. One lock guards every method.
   - `submit(self, body: dict[str, Any]) -> dict[str, Any]`: `body` has exactly the keys `args` (an object) and `requested_by` (1 to 64 characters of `[a-z0-9_-]`), else `ImageError`. It calls `parse_request` and `enqueue` and returns `{"id": ...}`.
   - `listing(self) -> dict[str, Any]`: `{"jobs": [...]}` from `jobs(100)` with only id, status, width, height, created, started and finished. The path, the error text, the workspace and the requester stay inside the worker.
   - `cancel(self, job_id: str) -> dict[str, Any]`: `{"cancelled": bool}`.
2. In src/aiplatform/inference/service.py give `WorkerService.__init__` an optional `images: ImageDesk | None = None`. After the token check the handler serves `GET /v1/images`, `POST /v1/images` and `POST /v1/images/cancel` (`{"id"}`). Without a desk they answer 404. An `ImageError` gives 400 with its message, which never holds the prompt. The body limits stay as they are. Every existing path behaves as today.
3. `main` gets `--images-db` (a path, default None) and builds the desk only when it is given. The LaunchAgent does not pass it yet.
Update the module docstring of service.py with one sentence.

## Tests
Create tests/aiplatform/test_rfg3_worker_images.py:
Run the service on port 0 as tests/aiplatform/test_inference_engine_service.py does.
- Submit, list and cancel work with the token; each gives 401 without it, and nothing was queued.
- Without a desk all three give 404, and `/v1/status` still works.
- The listing has exactly the seven keys and holds neither the prompt nor the workspace.
- A restricted data class, an extra argument, an extra body key, `args` as a list and a bad requester give 400; the 21st waiting job gives 400.
- A job left "running" in the file is "queued" after a new ImageDesk opens it.

## Read only these
- `sed -n '/^class WorkerService/,/^    def _line/p;/^def main/,$p' src/aiplatform/inference/service.py`
- `grep -n '    def ' -A3 src/aiplatform/inference/image_jobs.py`
- `sed -n 1,70p tests/aiplatform/test_inference_engine_service.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
