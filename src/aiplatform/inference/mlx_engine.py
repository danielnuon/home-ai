r"""The mlx-lm engine adapter behind `Engine` (spec 8.5; R-28; CDR-0002 picked mlx-lm).

It runs only inside the MLX worker service, a LaunchAgent in the Owner's session, because MLX
needs the Metal GPU and a GUI session to see it (5.3). ``mlx`` and ``mlx_lm`` are imported when
the engine is built, never at module import, so the rest of the platform and CI (Linux) load this
module without them; tests pass a stand-in for the two modules.

The 8.5 \[CHECK\] items, as built:

- **KV caps.** ``set_memory_limit`` caps MLX's memory and its buffer cache at the pool size; the
  worker refuses a prompt over the family's context target before it reaches the engine, so the
  KV cache never grows past the budget the lock planned. ``kv_bits`` stays off (CDR-0002 (d)).
- **Pause at the next token.** ``generate`` is a lazy generator that runs one decode step per
  ``next``; the worker simply stops calling it while Owner chat runs, so a batch stream pauses at
  its next token.
- **One MLX thread.** MLX streams belong to the thread that made them (mlx-lm's
  ``generation_stream`` is thread-local), and the service answers each request on a new thread.
  So every MLX call (loading, cache work, each decode step) runs on the engine's single ``mlx``
  thread; that also keeps two streams from driving MLX at once.
- **Prompt caches.** Each session (``cache_key``: a lead session, or one local-coder run) keeps a
  copy of its cache as it stood at the end of its last prompt, before anything was generated, up
  to ``PROMPT_CACHES`` sessions. The next turn prefills only what is new when the old prompt is a
  prefix of the new one. The copy is taken before generation because the resident model is
  hybrid (Qwen3.6-35B-A3B: 30 linear-attention layers whose state cannot be trimmed back), and
  the generated reply, thinking included, never matches the reply as the template re-renders it;
  trimming afterwards only worked for plain-attention models. Prompt-cache files on disk are not
  built yet (open item in 27.3).
"""

import contextlib
import gc
import time
from collections import OrderedDict, deque
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from importlib import import_module
from types import SimpleNamespace
from typing import Any

from aiplatform.inference.engine import EngineRequest, Token
from aiplatform.inference.mlx_batch import BatchDriver

PROMPT_CACHES = 4
"""Session cache copies kept in memory, least recently used dropped first (8.5)."""
PREFILL_STEP = 2048
"""Tokens per prefill chunk, mlx-lm's own default."""

SAMPLING = {"temp": 0.6, "top_p": 0.95, "top_k": 20}
"""Sampling for a call with a seed: Qwen3.6's own settings for coding with thinking on."""

THINK_OPEN = "<think>"
THINK_CLOSE = "</think>"


@dataclass
class _Cached:
    """A copy of a session's cache at the end of a prompt, and the prompt tokens it holds."""

    cache: list[Any]
    tokens: list[int] = field(default_factory=list)


@dataclass
class _Loaded:
    """A loaded model, its tokenizer and its size as loaded."""

    model: Any
    tokenizer: Any
    size_bytes: int
    caches: OrderedDict[str, _Cached] = field(default_factory=OrderedDict)
    driver: Any = None
    """The model's batch driver once a batched stream has run on it (R-64)."""


class MlxLmEngine:
    """`Engine` on mlx-lm: catalog names map to local model folders from ``models.lock``."""

    name = "mlx-lm"

    def __init__(
        self, paths: dict[str, str], mlx: Any = None, mlx_lm: Any = None, batch: bool = False
    ) -> None:
        """Bind catalog names to model folders; ``mlx`` and ``mlx_lm`` default to the real ones.

        ``batch`` decodes concurrent streams in one batch (R-64).
        """
        self.paths = paths
        self.mx = mlx if mlx is not None else import_module("mlx.core")
        self.lm = mlx_lm if mlx_lm is not None else _mlx_lm()
        self.models: dict[str, _Loaded] = {}
        self.thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")
        self.limit = 0
        self.batch = batch
        self.greedy: Any = None
        self.sampled: Any = None

    def _on_mlx[T](self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Run ``fn`` on the engine's one MLX thread and wait for it."""
        return self.thread.submit(fn, *args, **kwargs).result()

    # Memory

    def gpu_working_set_bytes(self) -> int:
        """MLX's recommended working-set limit for this GPU (8.4)."""
        if not hasattr(self.mx, "device_info"):
            return 0
        info = self._on_mlx(self.mx.device_info)
        return int(info.get("max_recommended_working_set_size", 0))

    def set_memory_limit(self, limit: int) -> None:
        """Cap MLX's memory and its buffer cache at ``limit`` bytes (8.4)."""
        self.limit = limit
        self._on_mlx(self._set_limits, limit)

    def _set_limits(self, limit: int) -> None:
        self.mx.set_memory_limit(limit)
        if hasattr(self.mx, "set_cache_limit"):
            self.mx.set_cache_limit(limit)

    def resident_bytes(self) -> int:
        """Memory MLX holds now: weights plus live KV caches."""
        return int(self._on_mlx(self.mx.get_active_memory))

    # Models

    def load(self, model: str, size_bytes: int) -> None:
        """Load a model's weights from its folder; ``MemoryError`` past the limit."""
        if model in self.models:
            return
        if self.limit and self.resident_bytes() + size_bytes > self.limit:
            raise MemoryError(f"loading {model} would pass the memory limit")
        weights, tokenizer = self._on_mlx(self.lm.load, self.paths[model])
        self.models[model] = _Loaded(weights, tokenizer, size_bytes)

    def unload(self, model: str) -> None:
        """Free a model's weights and its prompt caches."""
        loaded = self.models.pop(model, None)
        if loaded is None:
            return
        if loaded.driver is not None:
            self._on_mlx(loaded.driver.gen.close)
        loaded.caches.clear()
        del loaded
        self._on_mlx(self._free)

    def _free(self) -> None:
        gc.collect()
        if hasattr(self.mx, "clear_cache"):
            self.mx.clear_cache()

    def prefill_ms(self, model: str, tokens: int) -> float:
        """0: the real prefill is measured inside ``generate`` and reported on its first token."""
        del model, tokens
        return 0.0

    # Generation

    def generate(self, model: str, request: EngineRequest) -> Iterator[Token]:
        """Stream the model's answer to ``request.messages``, one decode step per ``next``.

        Args:
            model: A loaded catalog name.
            request: The chat, tools, thinking switch and limits.

        Yields:
            Token: Each step's words, the first with the measured prefill; then one with ``eos``.

        Raises:
            RuntimeError: The model is not loaded.
        """
        loaded = self.models.get(model)
        if loaded is None:
            raise RuntimeError(f"{model} is not loaded")
        prompt = self._prompt_ids(loaded, request)
        reasoning = request.think and self._opens_thinking(loaded, request)
        start = time.perf_counter()
        steps, cached = self._on_mlx(self._start, loaded, request, prompt)
        try:
            yield from self._tokens(steps, start, (len(prompt), cached), reasoning)
        finally:
            # Closing the steps runs mlx-lm's cleanup, which needs the MLX thread too.
            self._on_mlx(_close, steps)

    def _tokens(self, steps: Iterator[Any], start: float, sizes: tuple[int, int],
                reasoning: bool) -> Iterator[Token]:  # fmt: skip
        """Turn mlx-lm's steps, each run on the MLX thread, into tokens.

        ``sizes`` is the prompt's length and how many of its tokens came from the cache.
        """
        prompt_len, cached = sizes
        first = True
        while True:
            step = self._on_mlx(next, steps, None)
            if step is None:
                break
            text, in_thinking = step.text, reasoning
            if THINK_OPEN in text:
                reasoning = in_thinking = True
                text = text.replace(THINK_OPEN, "")
            if THINK_CLOSE in text:
                reasoning, in_thinking = False, True
                text = text.replace(THINK_CLOSE, "")
            extra: dict[str, Any] = {}
            if first:
                first = False
                # The prompt was prefilled before mlx-lm saw its last token, so the time to
                # this first token is the prefill.
                extra = {
                    "prefill_ms": (time.perf_counter() - start) * 1000,
                    "prompt_tokens": prompt_len,
                    "cached_tokens": cached,
                }
            if step.finish_reason == "stop":
                # The last response flushes the detokenizer's tail before ending the turn.
                if text:
                    yield Token(text, reasoning=in_thinking, **extra)
                    extra = {}
                yield Token("", eos=True, **extra)
                return
            yield Token(text, reasoning=in_thinking, **extra)
        yield Token("", eos=True)

    def _start(
        self, loaded: _Loaded, request: EngineRequest, prompt: list[int]
    ) -> tuple[Iterator[Any], int]:
        """On the MLX thread: prefill the prompt from the session's cache, then mlx-lm's steps.

        Also returns how many prompt tokens the session's cache already held.
        """
        cache, cached = self._prefilled(loaded, request.cache_key, prompt)
        if request.seed:
            self.mx.random.seed(request.seed)
        max_tokens = request.max_tokens or 2048
        if self.batch:
            return self._batched(loaded, request, prompt, cache, max_tokens), cached
        sampler = self._sampler(request.seed)
        steps: Iterator[Any] = self.lm.stream_generate(
            loaded.model,
            loaded.tokenizer,
            prompt[-1:],
            max_tokens=max_tokens,
            sampler=sampler,
            prompt_cache=cache,
        )
        return steps, cached

    def _batched(
        self,
        loaded: _Loaded,
        request: EngineRequest,
        prompt: list[int],
        cache: list[Any],
        max_tokens: int,
    ) -> "_BatchSteps":
        """On the MLX thread: add the stream to the model's batch (R-64).

        Streams with the same kind of sampler share one object, so the batch samples them in one
        call.
        """
        # A failed driver keeps its exception; the failed sequences are still in that generator.
        if loaded.driver is not None and loaded.driver.error is not None:
            failed, loaded.driver = loaded.driver, None
            with contextlib.suppress(Exception):
                failed.gen.close()
        if loaded.driver is None:
            loaded.driver = BatchDriver(self.lm.batch_generator(loaded.model, loaded.tokenizer))
        stream = loaded.driver.add(prompt[-1], cache, max_tokens, self._sampler(request.seed))
        return _BatchSteps(loaded.driver, stream, loaded.tokenizer.detokenizer)

    def _sampler(self, seed: int) -> Any:
        """The shared sampler: the likeliest token for seed 0, else :data:`SAMPLING`."""
        if not seed:
            if self.greedy is None:
                self.greedy = self.lm.make_sampler(temp=0.0)
            return self.greedy
        if self.sampled is None:
            self.sampled = self.lm.make_sampler(**SAMPLING)
        return self.sampled

    def _prompt_ids(self, loaded: _Loaded, request: EngineRequest) -> list[int]:
        """The chat rendered by the model's own template, as token ids."""
        kwargs: dict[str, Any] = {"add_generation_prompt": True, "enable_thinking": request.think}
        if request.tools:
            kwargs["tools"] = list(request.tools)
        ids = loaded.tokenizer.apply_chat_template(list(request.messages), **kwargs)
        return [int(i) for i in ids]

    def _opens_thinking(self, loaded: _Loaded, request: EngineRequest) -> bool:
        """Whether the template leaves the prompt inside an open thinking block."""
        text = loaded.tokenizer.apply_chat_template(
            list(request.messages), add_generation_prompt=True, enable_thinking=True,
            tokenize=False,
        )  # fmt: skip
        tail = str(text).rstrip()
        return tail.endswith(THINK_OPEN)

    def _prefilled(self, loaded: _Loaded, key: str, prompt: list[int]) -> tuple[list[Any], int]:
        """A cache holding all of ``prompt`` but its last token, reusing the session's copy.

        Returns the cache and how many tokens of the session's copy it reused.

        mlx-lm gets the last token to start generating from. The session keeps a copy of the
        cache as it is here, before anything is generated into it.
        """
        head = prompt[:-1]
        old = loaded.caches.pop(key, None) if key else None
        if (
            old is not None
            and len(old.tokens) <= len(head)
            and head[: len(old.tokens)] == old.tokens
        ):
            cache, todo = self.lm.copy_cache(old.cache), head[len(old.tokens) :]
        else:
            cache, todo = self.lm.make_prompt_cache(loaded.model), head
        if cache is None:  # a cache type that cannot be copied: no reuse
            cache, todo = self.lm.make_prompt_cache(loaded.model), head
        self.lm.prefill(loaded.model, cache, todo)
        kept = self.lm.copy_cache(cache) if key else None
        if kept is not None:
            loaded.caches[key] = _Cached(kept, list(head))
            while len(loaded.caches) > PROMPT_CACHES:
                loaded.caches.popitem(last=False)
        return cache, len(head) - len(todo)


def _close(steps: Iterator[Any]) -> None:
    """Close a generator early; a plain iterator has nothing to close."""
    close = getattr(steps, "close", None)
    if close is not None:
        close()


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

        Returns:
            SimpleNamespace: ``text`` (new words, maybe empty) and ``finish_reason``.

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


class _MlxLm:
    """The mlx-lm calls the engine uses, gathered from their modules."""

    def __init__(self) -> None:
        lm = import_module("mlx_lm")
        cache = import_module("mlx_lm.models.cache")
        sample = import_module("mlx_lm.sample_utils")
        self.mx = import_module("mlx.core")
        self.load = lm.load
        self.stream_generate = lm.stream_generate
        self.make_sampler = sample.make_sampler
        self.make_prompt_cache = cache.make_prompt_cache
        self.kv_cache = cache.KVCache
        self.arrays_cache = cache.ArraysCache
        self.batch_generator_cls = import_module("mlx_lm.generate").BatchGenerator

    def batch_generator(self, model: Any, tokenizer: Any) -> Any:
        """mlx-lm's continuous batcher for ``model``, stopping at its end tokens (R-64)."""
        stops = [[int(t)] for t in tokenizer.eos_token_ids]
        return self.batch_generator_cls(model, stop_tokens=stops)

    def prefill(self, model: Any, cache: list[Any], tokens: list[int]) -> None:
        """Run ``tokens`` through ``model`` into ``cache``, in chunks as mlx-lm does."""
        y = self.mx.array(tokens)
        while y.size:
            model(y[:PREFILL_STEP][None], cache=cache)
            self.mx.eval([c.state for c in cache])
            y = y[PREFILL_STEP:]

    def copy_cache(self, cache: list[Any]) -> list[Any] | None:
        """A copy of ``cache`` that later prefills and generation leave alone, or None.

        Only the two cache types the resident models use are copied: plain attention
        (``KVCache``, cut to its filled length) and linear attention (``ArraysCache``).
        """
        copies: list[Any] = []
        for layer in cache:
            if type(layer) is self.kv_cache:
                new = self.kv_cache()
                if layer.keys is not None:
                    n = layer.offset
                    new.keys = self.mx.array(layer.keys[..., :n, :])
                    new.values = self.mx.array(layer.values[..., :n, :])
                    new.offset = n
            elif type(layer) is self.arrays_cache:
                new = self.arrays_cache(len(layer.cache))
                new.cache = [None if a is None else self.mx.array(a) for a in layer.cache]
            else:
                return None
            copies.append(new)
        self.mx.eval([c.state for c in copies])
        return copies


def _mlx_lm() -> _MlxLm:
    """The real mlx-lm, imported now."""
    return _MlxLm()
