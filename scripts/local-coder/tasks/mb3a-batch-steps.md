---
id: mb3a-batch-steps
kind: feature
priority: 22
steps: 60
minutes: 30
data_class: public
replaces: [mb3-engine-batch-path]
allowed_paths:
  - src/aiplatform/inference/mlx_engine.py
  - tests/aiplatform/test_batch_steps.py
checks:
  - python -m pytest -q tests/aiplatform/test_batch_steps.py tests/aiplatform/test_inference_engine_service.py
  - ruff check src/aiplatform/inference/mlx_engine.py tests/aiplatform/test_batch_steps.py
  - ruff format --check src/aiplatform/inference/mlx_engine.py tests/aiplatform/test_batch_steps.py
---
# MLX engine: add the `_BatchSteps` reader and `_MlxLm.batch_generator` (nothing wired yet)

## Goal
R-64, first half of the split mb3. Add two self-contained pieces to
`src/aiplatform/inference/mlx_engine.py` that nothing calls yet: the class `_BatchSteps` and the
method `_MlxLm.batch_generator`. Task mb3b wires them in. Create the new file
`tests/aiplatform/test_batch_steps.py` with 6 tests of `_BatchSteps` only. Copy the code below
exactly; write each piece with one edit.

## Read only these
- `sed -n 30,40p src/aiplatform/inference/mlx_engine.py` (imports).
- `sed -n 270,300p src/aiplatform/inference/mlx_engine.py` (`_close`, `_MlxLm.__init__`).

## Do
1. Imports: add `from collections import deque`, `from types import SimpleNamespace` and
   `from aiplatform.inference.mlx_batch import BatchDriver` in their sorted places.
2. Add this class right after the `_close` function:
   ```python
   class _BatchSteps:
       """One batched stream as mlx-lm's steps: ``.text`` and ``.finish_reason`` per token.

       Each ``next`` runs on the MLX thread (the engine calls it there). An end token is not
       added to the text, as in mlx-lm's own ``stream_generate``.
       """

       def __init__(self, driver: BatchDriver, stream: int, detokenizer: Any) -> None:
           """Read ``stream`` from ``driver``, detokenizing as it goes."""
           self.driver = driver
           self.stream = stream
           self.detok = detokenizer
           self.pending: deque[Any] = deque()
           self.ended = False

       def __iter__(self) -> "_BatchSteps":
           """Itself."""
           return self

       def __next__(self) -> SimpleNamespace:
           """The next token's words, and its finish reason.

           Raises:
               StopIteration: The stream has ended.
           """
           if self.ended:
               raise StopIteration
           if not self.pending:
               self.pending.extend(self.driver.take(self.stream))
           if not self.pending:
               self.ended = True
               raise StopIteration
           step = self.pending.popleft()
           if step.finish != "stop":
               self.detok.add_token(step.token)
           if step.finish is not None:
               self.detok.finalize()
               self.ended = True
           return SimpleNamespace(text=self.detok.last_segment, finish_reason=step.finish)

       def close(self) -> None:
           """Leave the batch (safe to call twice)."""
           self.driver.close(self.stream)
   ```
3. In `_MlxLm.__init__`, add as its last line:
   `self.batch_generator_cls = import_module("mlx_lm.generate").BatchGenerator`
4. Add this method to `_MlxLm`, after `__init__`:
   ```python
   def batch_generator(self, model: Any, tokenizer: Any) -> Any:
       """mlx-lm's continuous batcher for ``model``, stopping at its end tokens (R-64)."""
       stops = [[int(t)] for t in tokenizer.eos_token_ids]
       return self.batch_generator_cls(model, stop_tokens=stops)
   ```
5. Run `ruff format` on both files.

## Tests (new file; use the real `BatchDriver` with this stand-in generator)
```python
from types import SimpleNamespace
from typing import Any

from aiplatform.inference.mlx_batch import BatchDriver
from aiplatform.inference.mlx_engine import _BatchSteps


class Gen:
    """One scripted sequence per insert; next() emits one token for each live one."""

    def __init__(self, *scripts: list[tuple[int, str | None]]) -> None:
        """Each script is (token, finish) pairs."""
        self.scripts = [list(s) for s in scripts]
        self.live: list[int] = []
        self.removed: list[int] = []

    def insert(self, prompts: Any, max_tokens: Any, caches: Any, samplers: Any = None) -> list[int]:
        """Uids count from 0."""
        self.live.append(len(self.live))
        return [self.live[-1]]

    def next(self) -> tuple[list[Any], list[Any]]:
        """One response per live sequence."""
        out = []
        for uid in list(self.live):
            token, finish = self.scripts[uid].pop(0)
            if finish:
                self.live.remove(uid)
            out.append(SimpleNamespace(uid=uid, token=token, finish_reason=finish))
        return [], out

    def remove(self, uids: list[int]) -> None:
        """Note removals."""
        self.removed += uids
        self.live = [u for u in self.live if u not in uids]


class Detok:
    """Characters are tokens; last_segment returns what is new since the last read."""

    def __init__(self) -> None:
        """Nothing pending."""
        self.pending = ""
        self.finalized = False

    def add_token(self, token: int) -> None:
        """Add one character."""
        self.pending += chr(token)

    def finalize(self) -> None:
        """Note the flush."""
        self.finalized = True

    @property
    def last_segment(self) -> str:
        """Pending text, then nothing."""
        text, self.pending = self.pending, ""
        return text


def reader(*script: tuple[int, str | None]) -> tuple[_BatchSteps, Gen, Detok]:
    """A `_BatchSteps` over one stream with ``script``."""
    gen = Gen(list(script))
    driver = BatchDriver(gen)
    stream = driver.add(1, ["cache"], 10, object())
    detok = Detok()
    return _BatchSteps(driver, stream, detok), gen, detok
```
1. Script `[(104, None), (105, None), (0, "stop")]`: `[s.text for s in steps]` is
   `["h", "i", ""]` and the finish reasons are `[None, None, "stop"]`.
2. The end token (`"stop"`) adds no text and `detok.finalized` is True after it.
3. A `"length"` finish: `[(97, None), (98, "length")]` gives texts `["a", "b"]`, last reason
   `"length"`.
4. After the finish, `next(steps, None)` is `None` (it stays ended).
5. `close()` after one token removes uid 0 from the generator (`gen.removed == [0]`); a
   second `close()` changes nothing.
6. `iter(steps) is steps`.

Give every test a one-line docstring and `-> None`. Do not use the name `steps` for a pytest
fixture.

## Do not
Change `MlxLmEngine`, `generate`, `_tokens`, `_start` or any other file.

## Done when
Every command under `checks` passes.
