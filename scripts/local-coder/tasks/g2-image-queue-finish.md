---
id: g2-image-queue-finish
kind: fix
priority: 43
depends_on: [g1-image-queue-next]
allowed_paths:
  - src/aiplatform/inference/image_jobs.py
  - tests/aiplatform/test_image_queue_finish.py
checks:
  - python -m pytest -q tests/aiplatform/test_image_queue_finish.py tests/aiplatform/test_image_queue_next.py tests/aiplatform/test_image_jobs.py
  - ruff check src/aiplatform/inference/image_jobs.py tests/aiplatform/test_image_queue_finish.py
  - ruff format --check src/aiplatform/inference/image_jobs.py tests/aiplatform/test_image_queue_finish.py
  - mypy src/aiplatform/inference/image_jobs.py
---
# Image queue: finish and cancel

## Goal
`src/aiplatform/inference/image_jobs.py` (decision 242): implement `ImageQueue.finish` and
`ImageQueue.cancel` exactly as their docstrings say, and test them in a new file
`tests/aiplatform/test_image_queue_finish.py`.

## How to work
- Read only: `grep -n "def \|^class\|^[A-Z_]* = " src/aiplatform/inference/image_jobs.py`, then
  `sed -n` the `ImageQueue` class. Do not read other modules or tests.
- Table: `image_jobs(id PK, request_json, status, output_path, error, created, started,
  finished)`; statuses queued, running, done, failed, cancelled. Use `?` placeholders only.
- `finish`: `status` not in `("done", "failed")` raises `ImageError` before any query; then
  `UPDATE image_jobs SET status = ?, output_path = ?, error = ?, finished = ? WHERE id = ? AND
  status = 'running'` with `output_path or None`, `error or None`, `self.clock()`;
  `cursor.rowcount != 1` raises `ImageError("no running job has that id")`.
- `cancel`: `UPDATE image_jobs SET status = 'cancelled', finished = ? WHERE id = ? AND status =
  'queued'`; return `cursor.rowcount == 1`.
- Delete the `_ = ...` lines in both and the `# noqa: DOC502 ...` comment after `finish`'s
  docstring. Keep `_not_written`. Change nothing else (`test_image_jobs.py` pins it).
- Fixture (verbatim):

```python
import sqlite3

import pytest

from aiplatform.inference.image_jobs import ImageError, ImageQueue, parse_request

ARGS = {"prompt": "a lighthouse", "workspace": "personal", "data_class": "internal"}


@pytest.fixture
def queue() -> ImageQueue:
    """A queue whose clock ticks 1, 2, 3, ... on each read."""
    ticks = iter(range(1, 10_000))
    return ImageQueue(sqlite3.connect(":memory:", isolation_level=None), lambda: next(ticks))


def row(queue: ImageQueue, job_id: str) -> sqlite3.Row:
    """One job's row."""
    return queue.conn.execute("SELECT * FROM image_jobs WHERE id = ?", (job_id,)).fetchone()
```
- Seed: `job = queue.enqueue(parse_request(ARGS, "aitools"))`, then `queue.start(job)` (both
  written) for a running job.
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 9):
1. `finish(job, "done", output_path="/m/a.png", error="")`: status done, output_path set, error
   None, finished not null.
2. `"failed"` with `output_path=""`, `error="boom"`: output_path None, error `"boom"`.
3. A second `finish` raises `ImageError` and the row is unchanged.
4. `finish` on a still-queued job raises `ImageError` and it stays queued.
5. `status="cancelled"` and `status="running"` raise `ImageError` (parametrize); row unchanged.
6. `cancel` of a queued job returns True; status cancelled; `next_queued()` is then None.
7. `cancel` of a running job returns False and it stays running.
8. `cancel("img_missing")` returns False.
9. `cancel("x' OR '1'='1")` returns False and the job stays queued.

## Do not
Change any other function, the schema, `test_image_jobs.py`, or any signature.

## Done when
Every command under `checks` passes.
