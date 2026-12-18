---
id: mb1-batch-driver-step
kind: feature
priority: 20
steps: 60
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/inference/mlx_batch.py
  - tests/aiplatform/test_mlx_batch.py
checks:
  - python -m pytest -q tests/aiplatform/test_mlx_batch.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/inference/mlx_batch.py tests/aiplatform/test_mlx_batch.py
  - ruff format --check src/aiplatform/inference/mlx_batch.py tests/aiplatform/test_mlx_batch.py
---
# Batched decode driver: write `add`, `step` and `live`

## Goal
R-64: concurrent model streams decode in one batch. `src/aiplatform/inference/mlx_batch.py`
holds `BatchDriver` with stub bodies. Write the bodies of `add`, `step` and the `live` property
exactly as their docstrings say. Leave `take`, `close` and `_not_written` alone (task
mb2-batch-driver-take writes those). Create `tests/aiplatform/test_mlx_batch.py` with about 9
tests.

## Read only these
- `cat src/aiplatform/inference/mlx_batch.py` (about 170 lines).

## Rules
- Do not change any class docstring, signature, constant or field (pinned by
  `tests/aiplatform/test_pivot_contracts.py`). You may edit method docstrings only to replace
  the line "mb1 adds ... with the body." by a proper `Raises:` section.
- In `add`: raise `ValueError` when `max_tokens < 1` before inserting. Call
  `self.gen.insert([[last_token]], [max_tokens], [cache], samplers=[sampler])`, take its one
  uid, store `_Stream(uid)` under `self.next_id`, set `self.by_uid[uid] = self.next_id`,
  increment `next_id`, return the stream id.
- In `step`: `_, responses = self.gen.next()` inside `try`; on any `BaseException` set
  `self.error`, mark every stream `done = True`, then `raise`. For each response: look up
  `self.by_uid.get(r.uid)`; skip when None; append `BatchToken(int(r.token), r.finish_reason)`
  to that stream's buffer; when `r.finish_reason` is not None set `done = True` and delete the
  uid from `by_uid`.
- `live` counts streams in `self.streams` whose `done` is False.

## Stand-in generator for the tests
```python
from types import SimpleNamespace
from typing import Any

from aiplatform.inference.mlx_batch import BatchDriver, BatchToken


class FakeGen:
    """A BatchGenerator stand-in: each uid has a scripted token list; next() emits one each."""

    def __init__(self, scripts: list[list[int]], stop: int = 0) -> None:
        """``scripts[i]`` is what the i-th inserted sequence generates; ``stop`` ends one."""
        self.scripts = scripts
        self.stop = stop
        self.live: dict[int, list[int]] = {}
        self.limits: dict[int, int] = {}
        self.inserted: list[dict[str, Any]] = []
        self.removed: list[int] = []
        self.fail: BaseException | None = None

    def insert(self, prompts: Any, max_tokens: Any, caches: Any, samplers: Any = None) -> list[int]:
        """Record the call; uids count from 0."""
        uid = len(self.inserted)
        self.inserted.append(
            {"prompts": prompts, "max_tokens": max_tokens, "caches": caches, "samplers": samplers}
        )
        self.live[uid] = list(self.scripts[uid])
        self.limits[uid] = max_tokens[0]
        return [uid]

    def next(self) -> tuple[list[Any], list[Any]]:
        """One token for every live sequence; a finished one leaves the batch."""
        if self.fail is not None:
            raise self.fail
        out = []
        for uid in list(self.live):
            token = self.live[uid].pop(0)
            self.limits[uid] -= 1
            finish = "stop" if token == self.stop else ("length" if self.limits[uid] == 0 else None)
            if finish:
                del self.live[uid]
            out.append(SimpleNamespace(uid=uid, token=token, finish_reason=finish))
        return [], out

    def remove(self, uids: list[int]) -> None:
        """Drop sequences from the batch."""
        for uid in uids:
            self.removed.append(uid)
            self.live.pop(uid, None)
```

## Tests to write
1. `add` returns 0 then 1, and `gen.inserted[0]` equals
   `{"prompts": [[7]], "max_tokens": [5], "caches": [cache], "samplers": [sampler]}` for
   `add(7, cache, 5, sampler)` (use `cache = ["c"]`, `sampler = object()`).
2. `add` with `max_tokens=0` raises `ValueError` and inserts nothing.
3. Two streams, one `step()`: each buffer holds exactly one token, the right one
   (`scripts=[[11, 12, 0], [21, 22, 0]]`: stream 0 gets `BatchToken(11)`, stream 1 gets
   `BatchToken(21)`).
4. Stepping until stream 0 ends: its last buffered token is `BatchToken(0, "stop")`, it is done,
   and its uid is no longer in `by_uid`.
5. `max_tokens=2` with script `[5, 6, 7]`: the buffer ends `BatchToken(6, "length")`.
6. `live` is 2 after two adds, 1 after one finishes, 0 after both.
7. A response for an unknown uid is ignored (call `driver.by_uid.pop(0)` before `step()`; stream
   0's buffer stays empty and nothing raises).
8. `gen.fail = RuntimeError("boom")`: `step()` raises it, `driver.error` is it, every stream is
   done, `live` is 0.
9. Buffers keep order over several steps: stream 0 with script `[1, 2, 3, 0]` stepped 4 times
   holds tokens `[1, 2, 3, 0]` in order.

Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.

## Do not
Change any other file, or `take` and `close`.

## Done when
Every command under `checks` passes.
