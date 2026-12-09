"""The one interface the MLX worker uses to reach an inference engine (spec 8.5, decision 207).

The platform layer (modes, caps, pause, accounting) stays its own; the engine behind it is a
measured choice among mlx-lm, vllm-metal and oMLX. Phase 0a picked mlx-lm (CDR-0002), and
``mlx_engine.MlxLmEngine`` is its adapter. `MockEngine` stays as a deterministic stand-in with the
sizes and speeds it is given, so every rule above the engine can be tested on any machine
(decision 213).
"""

import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from aiplatform.inference.families import GB


@dataclass(frozen=True)
class Token:
    """One generated token, and whether it is inside the thinking block.

    A real engine prefills inside its first step, so it reports the measured prefill time, the
    prompt's real length and how much of it a prompt cache already held on the first token it
    yields; later tokens leave all three at 0.
    """

    text: str
    reasoning: bool = False
    eos: bool = False
    prefill_ms: float = 0.0
    prompt_tokens: int = 0
    cached_tokens: int = 0


@dataclass(frozen=True)
class EngineRequest:
    """What the worker asks the engine to generate; content stays inside the worker.

    The messages and tools reach the engine and nothing else: the ledger records sizes only.

    Attributes:
        prompt_tokens: The prompt's length in tokens.
        cached_tokens: How many of those the prompt cache already holds.
        think: Whether the model's thinking mode is on.
        reasoning_budget: Where the engine closes the thinking block (8.8.2); the worker also
            stops a stream that passes it, in case a chat template ignores the budget.
        speculative: ``off``, ``prompt_lookup`` or ``mtp`` (8.8.4).
        seed: Sampling seed; attempts vary it (8.9.1).
        messages: The chat, as ``{"role", "content"}`` objects, for the model's chat template.
        tools: Tool definitions in the template's ``tools`` form.
        max_tokens: Where the engine stops on its own; the worker stops earlier at its caps.
        cache_key: Which prompt cache to reuse (a lead session); empty for none.
    """

    prompt_tokens: int
    cached_tokens: int = 0
    think: bool = False
    reasoning_budget: int = 0
    speculative: str = "off"
    seed: int = 0
    messages: tuple[dict[str, Any], ...] = ()
    tools: tuple[dict[str, Any], ...] = ()
    max_tokens: int = 0
    cache_key: str = ""


class Engine(Protocol):
    """The calls the worker makes on an engine."""

    name: str

    def gpu_working_set_bytes(self) -> int:
        """MLX ``device_info()["max_recommended_working_set_size"]`` (8.4)."""
        ...

    def set_memory_limit(self, limit: int) -> None:
        """Cap the engine's memory and cache use (8.4)."""
        ...

    def load(self, model: str, size_bytes: int) -> None:
        """Load a model's weights; raises ``MemoryError`` past the limit."""
        ...

    def unload(self, model: str) -> None:
        """Free a model's weights."""
        ...

    def prefill_ms(self, model: str, tokens: int) -> float:
        """Prefill ``tokens`` new prompt tokens and return the time it took."""
        ...

    def generate(self, model: str, request: EngineRequest) -> Iterator[Token]:
        """Yield tokens until end of sequence; the worker stops it early when it must."""
        ...

    def resident_bytes(self) -> int:
        """Memory in use now: weights plus live KV caches."""
        ...


Behavior = Literal["normal", "loop", "endless_thinking"]


@dataclass
class MockModel:
    """A stand-in model: its size, speeds and how it behaves.

    Attributes:
        size_bytes: Weights in memory.
        decode_tps: Tokens per second for one stream.
        prefill_tps: Prompt tokens per second.
        answer_tokens: How long a normal answer is.
        reasoning_tokens: How long a normal thinking block is.
        behavior: ``loop`` repeats one 32-token span; ``endless_thinking`` never closes thinking.
        kv_bytes_per_token: KV cache per context token.
    """

    size_bytes: int
    decode_tps: float = 80.0
    prefill_tps: float = 2_000.0
    answer_tokens: int = 64
    reasoning_tokens: int = 0
    behavior: Behavior = "normal"
    kv_bytes_per_token: int = 20 * 1024


@dataclass
class MockEngine:
    """A deterministic engine for tests and for the selector before Phase 0a.

    ``token_delay_s`` makes each token take real time, so tests can interleave streams.
    """

    models: dict[str, MockModel]
    working_set: int = 48 * GB
    token_delay_s: float = 0.0
    name: str = "mock"
    loaded: set[str] = field(default_factory=set)
    limit: int = 0
    live_kv: int = 0
    peak_bytes: int = 0
    loads: int = 0

    def gpu_working_set_bytes(self) -> int:
        """The working-set limit this stand-in reports."""
        return self.working_set

    def set_memory_limit(self, limit: int) -> None:
        """Record the cap; loads past it fail as MLX's would."""
        self.limit = limit

    def load(self, model: str, size_bytes: int) -> None:
        """Load a model if it fits under the cap."""
        if self.limit and self._weights() + size_bytes > self.limit:
            raise MemoryError(f"loading {model} would pass the memory limit")
        self.loaded.add(model)
        self.loads += 1
        self._note_peak()

    def unload(self, model: str) -> None:
        """Unload a model."""
        self.loaded.discard(model)

    def prefill_ms(self, model: str, tokens: int) -> float:
        """Simulated prefill time from the model's prefill speed."""
        return 1000.0 * tokens / self.models[model].prefill_tps

    def generate(self, model: str, request: EngineRequest) -> Iterator[Token]:
        """Yield the model's scripted tokens, holding its KV cache while the stream lives."""
        if model not in self.loaded:
            raise RuntimeError(f"{model} is not loaded")
        spec = self.models[model]
        kv = request.prompt_tokens * spec.kv_bytes_per_token
        self.live_kv += kv
        self._note_peak()
        try:
            yield from self._script(spec, request)
        finally:
            self.live_kv -= kv

    def resident_bytes(self) -> int:
        """Weights of loaded models plus live KV caches."""
        return self._weights() + self.live_kv

    def _script(self, spec: MockModel, request: EngineRequest) -> Iterator[Token]:
        """The tokens a stand-in model produces."""
        thinking = min(spec.reasoning_tokens, request.reasoning_budget) if request.think else 0
        if spec.behavior == "endless_thinking" and request.think:
            thinking = 10**9
        for i in range(thinking):
            yield self._tick(Token(f"r{i % 97}", reasoning=True))
        if spec.behavior == "loop":
            i = 0
            while True:
                yield self._tick(Token(f"l{i % 32}"))
                i += 1
        for i in range(spec.answer_tokens):
            yield self._tick(Token(f"a{(i + request.seed) % 1000}"))
        yield Token("", eos=True)

    def _tick(self, token: Token) -> Token:
        """Pass a token through, after the configured delay."""
        if self.token_delay_s:
            time.sleep(self.token_delay_s)
        return token

    def _weights(self) -> int:
        """Weights of loaded models."""
        return sum(self.models[m].size_bytes for m in self.loaded)

    def _note_peak(self) -> None:
        """Keep the highest memory use seen."""
        self.peak_bytes = max(self.peak_bytes, self.resident_bytes())
