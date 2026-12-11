---
id: g1-image-queue-next
kind: fix
priority: 42
allowed_paths:
  - src/aiplatform/inference/image_jobs.py
  - tests/aiplatform/test_image_queue_next.py
checks:
  - python -m pytest -q tests/aiplatform/test_image_queue_next.py tests/aiplatform/test_image_jobs.py
  - ruff check src/aiplatform/inference/image_jobs.py tests/aiplatform/test_image_queue_next.py
  - ruff format --check src/aiplatform/inference/image_jobs.py tests/aiplatform/test_image_queue_next.py
  - mypy src/aiplatform/inference/image_jobs.py
---
# Image queue: next job and start

## Goal
`src/aiplatform/inference/image_jobs.py` (decision 242): implement `ImageQueue.next_queued` and
`ImageQueue.start` exactly as their docstrings say, and test them in a new file
`tests/aiplatform/test_image_queue_next.py`.

## How to work
- Read only: `grep -n "def \|^class\|^[A-Z_]* = " src/aiplatform/inference/image_jobs.py`, then
  `sed -n` the `ImageQueue` class and `request_from_json`. Do not read other modules or tests.
- Table: `image_jobs(id PK, request_json, status, output_path, error, created, started,
  finished)`. `row_factory` is `sqlite3.Row`. Use `?` placeholders only.
- `next_queued`: `SELECT id, request_json FROM image_jobs WHERE status = 'queued' ORDER BY
  created, id LIMIT 1`; None when no row, else `(row["id"], request_from_json(row["request_json"]))`.
- `start`: `UPDATE image_jobs SET status = 'running', started = ? WHERE id = ? AND status =
  'queued'` with `self.clock()`; `cursor.rowcount != 1` raises `ImageError("no queued job has
  that id")`.
- Delete the `_ = job_id` line in `start` and the `# noqa: DOC502 ...` comment after its
  docstring. Keep `_not_written` (other methods still use it). Change nothing else:
  `test_image_jobs.py` pins every other function's source and fails if you do.
- Fixture (verbatim):

```python
import sqlite3

import pytest

from aiplatform.inference.image_jobs import ImageError, ImageQueue, ImageRequest, parse_request

ARGS = {"prompt": "a lighthouse", "workspace": "personal", "data_class": "internal"}


@pytest.fixture
def queue() -> ImageQueue:
    """A queue whose clock ticks 1, 2, 3, ... on each read."""
    ticks = iter(range(1, 10_000))
    return ImageQueue(sqlite3.connect(":memory:", isolation_level=None), lambda: next(ticks))


def request(seed: int) -> ImageRequest:
    """A checked request with this seed."""
    return parse_request({**ARGS, "seed": seed}, "aitools")
```
- Seed with `queue.enqueue(request(1))` (written). Read rows with `queue.conn.execute(...)`.
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8):
1. Empty queue: `next_queued()` is None.
2. Two jobs: `next_queued()` returns the first id and its request (seed 1).
3. After `start(first)`, `next_queued()` returns the second.
4. `start` sets status `running` and a non-null `started`.
5. `start` twice on one id raises `ImageError` the second time.
6. `start("img_missing")` raises `ImageError`.
7. A job whose status was set to `cancelled` with a direct UPDATE is skipped by `next_queued`.
8. `start("x' OR '1'='1")` raises `ImageError` and both jobs stay `queued`.

## Do not
Change any other function, the schema, `test_image_jobs.py`, or any signature.

## Done when
Every command under `checks` passes.
