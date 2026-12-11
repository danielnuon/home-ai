---
id: g3-image-queue-list
kind: fix
priority: 44
depends_on: [g2-image-queue-finish]
allowed_paths:
  - src/aiplatform/inference/image_jobs.py
  - tests/aiplatform/test_image_queue_list.py
checks:
  - python -m pytest -q tests/aiplatform/test_image_queue_list.py tests/aiplatform/test_image_queue_finish.py tests/aiplatform/test_image_queue_next.py tests/aiplatform/test_image_jobs.py
  - ruff check src/aiplatform/inference/image_jobs.py tests/aiplatform/test_image_queue_list.py
  - ruff format --check src/aiplatform/inference/image_jobs.py tests/aiplatform/test_image_queue_list.py
  - mypy src/aiplatform/inference/image_jobs.py
  - vulture
---
# Image queue: recovery and listing

## Goal
`src/aiplatform/inference/image_jobs.py` (decision 242): implement `ImageQueue.requeue_running`
and `ImageQueue.jobs` exactly as their docstrings say, test them in a new file
`tests/aiplatform/test_image_queue_list.py`, and remove the stub helper.

## How to work
- Read only: `grep -n "def \|^class\|^[A-Z_]* = " src/aiplatform/inference/image_jobs.py`, then
  `sed -n` the `ImageQueue` class, `request_from_json` and `_not_written`.
- `requeue_running`: `UPDATE image_jobs SET status = 'queued', started = NULL WHERE status =
  'running'`; return `cursor.rowcount`.
- `jobs`: clamp `limit` to 1..200; `SELECT id, status, request_json, output_path, error, created,
  started, finished FROM image_jobs ORDER BY created DESC, id DESC LIMIT ?`; for each row build
  a dict with `id`, `status`, `width`, `height`, `workspace`, `requested_by` (from
  `request_from_json(row["request_json"])`), `output_path`, `error`, `created`, `started`,
  `finished`. Never include the prompt.
- Delete the `_ = limit` line, AND the whole `_not_written` function plus `NoReturn` from the
  `typing` import (nothing uses them now). Change nothing else (`test_image_jobs.py` pins it).
- Fixture (verbatim):

```python
import sqlite3

import pytest

from aiplatform.inference.image_jobs import ImageQueue, parse_request

ARGS = {"prompt": "a secret lighthouse", "workspace": "personal", "data_class": "internal"}


@pytest.fixture
def queue() -> ImageQueue:
    """A queue whose clock ticks 1, 2, 3, ... on each read."""
    ticks = iter(range(1, 10_000))
    return ImageQueue(sqlite3.connect(":memory:", isolation_level=None), lambda: next(ticks))
```
- Seed with `queue.enqueue(parse_request(ARGS, "aitools"))`, `queue.start(id)`,
  `queue.finish(...)`, `queue.cancel(id)` (all written by now).
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8):
1. `requeue_running()` with no running job returns 0.
2. Two running, one done: returns 2; both are queued with `started` None; the done one stays done.
3. After requeue, `next_queued()` returns the older of the two.
4. `jobs()` lists newest first.
5. Each item has exactly the 11 keys above, and `"a secret lighthouse"` appears in no value
   (check `repr(item)`).
6. `jobs(limit=2)` returns 2 of 3; `jobs(limit=0)` returns 1; `jobs(limit=10_000)` returns all.
7. A done job's item carries its `output_path`; a failed one its `error`.
8. Empty queue: `jobs()` is `[]`.

## Do not
Change any other function, the schema, `test_image_jobs.py`, or any signature.

## Done when
Every command under `checks` passes.
