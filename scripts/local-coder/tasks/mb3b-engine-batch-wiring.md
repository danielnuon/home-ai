---
id: mb3b-engine-batch-wiring
kind: feature
priority: 22
steps: 70
minutes: 40
data_class: public
replaces: [mb3-engine-batch-path]
depends_on: [mb3a-batch-steps]
allowed_paths:
  - src/aiplatform/inference/mlx_engine.py
  - tests/aiplatform/test_mlx_engine_batch.py
checks:
  - python -m pytest -q tests/aiplatform/test_mlx_engine_batch.py tests/aiplatform/test_batch_steps.py tests/aiplatform/test_inference_engine_service.py
  - ruff check src/aiplatform/inference/mlx_engine.py tests/aiplatform/test_mlx_engine_batch.py
  - ruff format --check src/aiplatform/inference/mlx_engine.py tests/aiplatform/test_mlx_engine_batch.py
---
# MLX engine: wire the opt-in batched decode path

## Goal
R-64, second half of the split mb3. `_BatchSteps` and `_MlxLm.batch_generator` exist (task
mb3a). Wire them in so `MlxLmEngine(paths, batch=True)` decodes every stream on a model in one
batch. `batch=False` (the default) must behave exactly as today. Create the new test file
`tests/aiplatform/test_mlx_engine_batch.py` with 6 tests. Make each numbered change as its own
small edit; do not rewrite the file.

## Read only these
- `sed -n 55,90p src/aiplatform/inference/mlx_engine.py` (`_Loaded`, `__init__`).
- `sed -n 118,130p src/aiplatform/inference/mlx_engine.py` (`unload`).
- `sed -n 206,230p src/aiplatform/inference/mlx_engine.py` (`_start`).

## Do
1. `_Loaded` gets one more field, last: `driver: Any = None` with docstring
   `"""The model's batch driver once a batched stream has run on it (R-64)."""`.
2. `MlxLmEngine.__init__(self, paths, mlx=None, mlx_lm=None, batch=False)`: store
   `self.batch = batch` and `self.greedy: Any = None`. Add to the docstring:
   "``batch`` decodes concurrent streams in one batch (R-64)."
3. In `unload`, before `loaded.caches.clear()`:
   ```python
   if loaded.driver is not None:
       self._on_mlx(loaded.driver.gen.close)
   ```
4. Replace the body of `_start` (everything after its docstring) with:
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
5. Add this method right after `_start`:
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
6. Run `ruff format` on both files.

## Tests (new file)
Copy the stand-ins `FakeCache`, `FakeTokenizer`, `FakeLm` and `fake_mx` from
`sed -n 60,148p tests/aiplatform/test_inference_engine_service.py` (do not import them). Then:
- Give your `FakeTokenizer` `eos_token_ids = [0]` and a `detokenizer` property returning a new
  `Detok` (copy `Detok` from `sed -n 50,80p tests/aiplatform/test_batch_steps.py`).
- `class BatchLm(FakeLm)` with a dataclass field `gen: Any = None` and `calls: int = 0`;
  `batch_generator(model, tokenizer)` creates `Gen(...)` once (copy `Gen` from
  `sed -n 1,50p tests/aiplatform/test_batch_steps.py`), counts calls, returns it;
  `make_sampler(temp)` returns `object()`.
- `engine = MlxLmEngine({"m": "m"}, mlx=fake_mx(), mlx_lm=lm, batch=True)`, then
  `engine.load("m", 1)`; a chat is
  `list(engine.generate("m", EngineRequest(0, messages=({"role": "user", "content": "hi"},), max_tokens=10, cache_key="s1")))`.

1. A batched chat with script `[(104, None), (105, None), (0, "stop")]` returns tokens whose
   texts join to `"hi"` and whose last token has `eos` True.
2. Two chats on one engine call `batch_generator` once.
3. A greedy chat and a second greedy chat use the same sampler object (record `samplers` in
   `Gen.insert`); a chat with `seed=3` uses a different one.
4. Closing the generator returned by `engine.generate` after its first token removes that
   stream's uid from `Gen`.
5. `engine.unload("m")` after a batched chat calls `gen.close()` (give `Gen` a `close` that
   sets `closed = True`).
6. With `batch=False`, `batch_generator` is never called and the reply is `FakeLm`'s.

Give every test a one-line docstring and `-> None`.

## Do not
Change `generate`, `_tokens`, `_prefilled`, `_BatchSteps`, the cache copy code or other files.

## Done when
Every command under `checks` passes (the existing engine tests must still pass unchanged).
