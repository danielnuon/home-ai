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
- **Prompt caches.** Each lead session (``cache_key``) keeps its KV cache in memory between turns,
  up to ``PROMPT_CACHES`` sessions; the next turn prefills only what is new when the old prompt
  is a prefix of the new one (or the cache can be trimmed back to the common prefix). Prompt-cache
  files on disk are not built yet (open item in 27.3).
"""

import gc
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from importlib import import_module
from typing import Any

from aiplatform.inference.engine import EngineRequest, Token

PROMPT_CACHES = 4
"""Lead-session KV caches kept in memory, least recently used dropped first (8.5)."""

THINK_OPEN = "<think>"
THINK_CLOSE = "</think>"


@dataclass
class _Cached:
    """A session's KV cache and the tokens it holds."""

    cache: list[Any]
    tokens: list[int] = field(default_factory=list)


@dataclass
class _Loaded:
    """A loaded model, its tokenizer and its size as loaded."""

    model: Any
    tokenizer: Any
    size_bytes: int
    caches: OrderedDict[str, _Cached] = field(default_factory=OrderedDict)


class MlxLmEngine:
    """`Engine` on mlx-lm: catalog names map to local model folders from ``models.lock``."""

    name = "mlx-lm"

    def __init__(self, paths: dict[str, str], mlx: Any = None, mlx_lm: Any = None) -> None:
        """Bind catalog names to model folders; ``mlx`` and ``mlx_lm`` default to the real ones."""
        self.paths = paths
        self.mx = mlx if mlx is not None else import_module("mlx.core")
        self.lm = mlx_lm if mlx_lm is not None else _mlx_lm()
        self.models: dict[str, _Loaded] = {}
        self.thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")
        self.limit = 0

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
        cached, steps = self._on_mlx(self._start, loaded, request, prompt)
        try:
            yield from self._tokens(steps, cached, len(prompt), reasoning)
        finally:
            # Closing the steps runs mlx-lm's cleanup, which needs the MLX thread too.
            self._on_mlx(_close, steps)

    def _tokens(self, steps: Iterator[Any], cached: _Cached, prompt_len: int,
                reasoning: bool) -> Iterator[Token]:  # fmt: skip
        """Turn mlx-lm's steps, each run on the MLX thread, into tokens."""
        start, first = time.perf_counter(), True
        while True:
            step = self._on_mlx(next, steps, None)
            if step is None:
                break
            # mlx-lm feeds each token it hands out (the end-of-turn one too) through the model
            # before handing it out, so the cache holds the prompt and every step seen here.
            cached.tokens.append(int(step.token))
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
                measured = step.prompt_tokens / step.prompt_tps * 1000 if step.prompt_tps else 0
                extra = {
                    "prefill_ms": measured or (time.perf_counter() - start) * 1000,
                    "prompt_tokens": prompt_len,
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

    def _start(self, loaded: _Loaded, request: EngineRequest,
               prompt: list[int]) -> tuple[_Cached, Iterator[Any]]:  # fmt: skip
        """On the MLX thread: the session's cache and mlx-lm's (lazy) step generator."""
        cached, fresh = self._cache_for(loaded, request.cache_key, prompt)
        sampler = self.lm.make_sampler(temp=0.0 if not request.seed else 0.7)
        if request.seed:
            self.mx.random.seed(request.seed)
        steps = self.lm.stream_generate(
            loaded.model,
            loaded.tokenizer,
            fresh,
            max_tokens=request.max_tokens or 2048,
            sampler=sampler,
            prompt_cache=cached.cache,
        )
        return cached, steps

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

    def _cache_for(self, loaded: _Loaded, key: str, prompt: list[int]) -> tuple[_Cached, list[int]]:
        """The session's cache, cut to what ``prompt`` shares with it, and the tokens to prefill."""
        made = self.lm.make_prompt_cache(loaded.model)
        if not key:
            return _Cached(made, list(prompt)), prompt
        old = loaded.caches.pop(key, None)
        entry, fresh = _Cached(made, list(prompt)), prompt
        if old is not None:
            common = _common_prefix(old.tokens, prompt)
            # Keep at least one new token to prefill, so the model has something to answer from.
            common = min(common, len(prompt) - 1)
            extra = len(old.tokens) - common
            if common > 0 and (extra == 0 or self.lm.can_trim_prompt_cache(old.cache)):
                if extra:
                    self.lm.trim_prompt_cache(old.cache, extra)
                entry = _Cached(old.cache, list(prompt))
                fresh = prompt[common:]
        loaded.caches[key] = entry
        while len(loaded.caches) > PROMPT_CACHES:
            loaded.caches.popitem(last=False)
        return entry, fresh


def _close(steps: Iterator[Any]) -> None:
    """Close a generator early; a plain iterator has nothing to close."""
    close = getattr(steps, "close", None)
    if close is not None:
        close()


def _common_prefix(a: list[int], b: list[int]) -> int:
    """How many leading tokens ``a`` and ``b`` share."""
    n = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        n += 1
    return n


class _MlxLm:
    """The mlx-lm calls the engine uses, gathered from their modules."""

    def __init__(self) -> None:
        lm = import_module("mlx_lm")
        cache = import_module("mlx_lm.models.cache")
        sample = import_module("mlx_lm.sample_utils")
        self.load = lm.load
        self.stream_generate = lm.stream_generate
        self.make_sampler = sample.make_sampler
        self.make_prompt_cache = cache.make_prompt_cache
        self.can_trim_prompt_cache = cache.can_trim_prompt_cache
        self.trim_prompt_cache = cache.trim_prompt_cache


def _mlx_lm() -> _MlxLm:
    """The real mlx-lm, imported now."""
    return _MlxLm()
