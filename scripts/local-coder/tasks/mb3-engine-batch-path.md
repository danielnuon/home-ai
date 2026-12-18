---
id: mb3-engine-batch-path
kind: feature
priority: 22
steps: 70
minutes: 40
data_class: public
depends_on: [mb2-batch-driver-take]
allowed_paths:
  - src/aiplatform/inference/mlx_engine.py
  - tests/aiplatform/test_mlx_engine_batch.py
checks:
  - python -m pytest -q tests/aiplatform/test_mlx_engine_batch.py tests/aiplatform/test_inference_engine_service.py tests/aiplatform/test_mlx_batch.py tests/aiplatform/test_mlx_batch_take.py
  - ruff check src/aiplatform/inference/mlx_engine.py tests/aiplatform/test_mlx_engine_batch.py
  - ruff format --check src/aiplatform/inference/mlx_engine.py tests/aiplatform/test_mlx_engine_batch.py
---
# MLX engine: an opt-in batched decode path on `BatchDriver`

## Goal
R-64. With `MlxLmEngine(paths, batch=True)`, every stream on a model decodes in one mlx-lm
`BatchGenerator` through `BatchDriver` (`src/aiplatform/inference/mlx_batch.py`, finished).
`batch=False` (the default) must behave exactly as today. Prefill and the session prompt caches
do not change: the stream is added with the prefilled cache and the prompt's last token.
Create the new test file `tests/aiplatform/test_mlx_engine_batch.py` with about 8 tests.

## Read only these
- `sed -n 40,90p src/aiplatform/inference/mlx_engine.py` (constants, `_Loaded`, `__init__`).
- `sed -n 115,135p src/aiplatform/inference/mlx_engine.py` (`unload`).
- `sed -n 205,230p src/aiplatform/inference/mlx_engine.py` (`_start`).
- `sed -n 270,300p src/aiplatform/inference/mlx_engine.py` (`_close`, `_MlxLm.__init__`).
- `sed -n 60,155p tests/aiplatform/test_inference_engine_service.py` (the stand-ins
  `FakeCache`, `FakeTokenizer`, `FakeLm`, `fake_mx`, `chat`; copy what you need, do not import).
- `sed -n 60,140p src/aiplatform/inference/mlx_batch.py` (`BatchToken`, `BatchDriver.add`).

## Do
1. Imports in `mlx_engine.py`: `from aiplatform.inference.mlx_batch import BatchDriver`.
2. `_Loaded` gets one more field, last: `driver: Any = None` with docstring
   `"""The model's batch driver once a batched stream has run on it (R-64)."""`.
3. `MlxLmEngine.__init__(self, paths, mlx=None, mlx_lm=None, batch=False)`: store
   `self.batch = batch` and `self.greedy: Any = None`. Add one line to the docstring:
   "``batch`` decodes concurrent streams in one batch (R-64)."
4. In `unload`, before `loaded.caches.clear()`:
   ```python
   if loaded.driver is not None:
       self._on_mlx(loaded.driver.gen.close)
   ```
5. Replace the body of `_start` after the `_prefilled` line so it reads:
   ```python
   cache, cached = self._prefilled(loaded, request.cache_key, prompt)
   if request.seed:
       self.mx.random.seed(request.seed)
   max_tokens = request.max_tokens or 2048
   if self.batch:
       return self._batched(loaded, request, prompt, cache, max_tokens), cached
   sampler = self.lm.make_sampler(temp=0.0 if not request.seed else 0.7)
   steps: Iterator[Any] = self.lm.stream_generate(
       loaded.model,
       loaded.tokenizer,
       prompt[-1:],
       max_tokens=max_tokens,
       sampler=sampler,
       prompt_cache=cache,
   )
   return steps, cached
   ```
6. Add this method to `MlxLmEngine`, after `_start`:
   ```python
   def _batched(self, loaded: _Loaded, request: EngineRequest, prompt: list[int],
                cache: list[Any], max_tokens: int) -> "_BatchSteps":  # fmt: skip
       """On the MLX thread: add the stream to the model's batch (R-64).

       Greedy streams share one sampler object, so the batch samples them in one call.
       """
       if loaded.driver is None:
           loaded.driver = BatchDriver(self.lm.batch_generator(loaded.model, loaded.tokenizer))
       if request.seed:
           sampler = self.lm.make_sampler(temp=0.7)
       else:
           if self.greedy is None:
               self.greedy = self.lm.make_sampler(temp=0.0)
           sampler = self.greedy
       stream = loaded.driver.add(prompt[-1], cache, max_tokens, sampler)
       return _BatchSteps(loaded.driver, stream, loaded.tokenizer.detokenizer)
   ```
7. Add this class after `_close`:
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
   Add `from collections import deque` and `from types import SimpleNamespace` to the imports.
8. In `_MlxLm.__init__` add `self.batch_generator_cls = import_module("mlx_lm.generate").BatchGenerator`,
   and add this method to `_MlxLm`:
   ```python
   def batch_generator(self, model: Any, tokenizer: Any) -> Any:
       """mlx-lm's continuous batcher for ``model``, stopping at its end tokens (R-64)."""
       stops = [[int(t)] for t in tokenizer.eos_token_ids]
       return self.batch_generator_cls(model, stop_tokens=stops)
   ```
9. Run `ruff format` on both files.

## Test stand-ins (add to the new test file, with the copied ones)
- `FakeDetok`: `add_token(t)` appends `chr(t)` to a pending string; `last_segment` (property)
  returns the pending string and empties it; `finalize()` does nothing.
- Give your copy of `FakeTokenizer` `eos_token_ids = [0]` and a `detokenizer` property that
  returns a new `FakeDetok()`.
- `FakeBatchGen(scripts)`: same shape as the `FakeGen` in `tests/aiplatform/test_mlx_batch.py`
  (`sed -n 1,80p` of it; copy the class) plus `close()` that sets `self.closed = True`.
- `BatchLm(FakeLm)`: `batch_generator(model, tokenizer)` returns one shared `FakeBatchGen` and
  counts calls; `make_sampler(temp)` returns `object()` (a new object each call).

## Tests to write
1. `batch=True`: one chat returns the scripted characters as words (script `[ord("h"),
   ord("i"), 0]` gives tokens whose texts join to `"hi"`, then an `eos` token).
2. The stream was inserted with the prompt's last token only (`gen.inserted[0]["prompts"] ==
   [[last]]` where `last` is the last id of the rendered prompt) and the prefilled cache holds
   every prompt token but the last (`lm.prefilled[0]` has length `len(prompt) - 1`).
3. Two chats on the same engine use one generator (`batch_generator` called once) and two uids.
4. Two greedy chats pass the very same sampler object (`is`); a chat with `seed=3` gets another.
5. Closing the token iterator early (take one token, then `close()` the generator returned by
   `engine.generate`) calls `gen.remove` with that stream's uid.
6. A `"length"` finish: script `[ord("a"), ord("b"), ord("c")]` with `max_tokens=2` gives `"ab"`
   then `eos`.
7. `unload("m")` after a batched chat calls the generator's `close()`.
8. `batch=False` (default) never calls `batch_generator` and still returns the reply of
   `FakeLm.stream_generate`.

Give every test a one-line docstring and `-> None`.

## Do not
Change `generate`, `_tokens`, `_prefilled`, the cache copy code, or any other file.

## Done when
Every command under `checks` passes (the existing engine tests must still pass unchanged).
