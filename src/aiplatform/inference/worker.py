"""The MLX worker: the platform's layer over the engine (spec 8.5, 8.8).

It serves one call at a time per stream and enforces, per call:

- the family's answer cap and reasoning ceiling, with stop reason ``cap`` (8.8.2);
- the loop guard: a stream whose last 128 tokens are one 32-token span four times is stopped
  with stop reason ``loop`` and retried once with another seed; a second loop fails the step;
- queue order and pause: while an interactive call runs, batch streams on the pool stop at their
  next token and resume afterwards (8.5); batch streams are limited to the plan's stream count;
- preemption: a stream whose model leaves the pool stops with ``preempted``; a cancelled one with
  ``cancelled``.

Each call returns a `CallRecord` with counts and timings only; the router writes it to the
ledger (8.8.1). The words go to the caller's ``on_token`` as they stream, never to the ledger.
"""

import contextlib
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import IntEnum
from typing import Any

from aiplatform.inference.arbiter import Arbiter, Mode, SwitchRefused
from aiplatform.inference.engine import EngineRequest, Token
from aiplatform.inference.families import SPECS, Family
from aiplatform.inference.ledger import CallRecord

LOOP_SPAN = 32
LOOP_REPEATS = 4
LOCAL_CONCURRENCY_LIMIT = 8
"""``limits.local_concurrency`` in ``policy.yaml`` (22.2); batch streams never exceed it."""


class Priority(IntEnum):
    """Queue order (8.5): lower runs first."""

    INTERACTIVE = 0
    GATE = 1
    SCHEDULED = 2
    BATCH = 3


class ContextTooLong(ValueError):
    """The prompt is over the family's context target, or a second stream over 32k (8.5).

    The router then runs the input map-reduce, or sends it to cloud under ``context_overflow``.
    """


LONG_CONTEXT = 32_768
# How long a request above 32k waits for the one long slot before it is refused (decision 251).
LONG_WAIT_S = 900.0
SWITCH_WAIT_S = 120.0  # How long a mode switch waits for the running calls to stop.


class NotLoaded(RuntimeError):
    """The family's model is not in the pool; the call waits for its batch window."""


class EngineUnavailable(ConnectionError):
    """The worker service is not answering (the Owner is logged out, or it is restarting)."""


class EngineFailed(RuntimeError):
    """The worker service answered, but the engine raised while serving the call."""


type TokenSink = Callable[[Token, int], None]
"""Receives each token the worker lets through, with the attempt number (0, or 1 after a loop)."""


@dataclass
class Call:
    """One request to the worker. The ledger gets its sizes; only the engine sees its messages.

    Attributes:
        family: The caller's task family.
        role: The calling role.
        prompt_tokens: Assembled prompt length.
        cached_tokens: Prompt tokens already in a prompt cache.
        priority: Queue class (8.5).
        think: Thinking mode on, at the family's ceiling unless ``reasoning_budget`` is set.
        reasoning_budget: Override for this call (the difficulty router's T1).
        task_id: The task, for the ledger.
        seed: Sampling seed.
        cancel: Set to stop the stream.
        model: A loaded model to use instead of the family's (the difficulty router's T2).
        messages: The chat for the model's template; empty on the stand-in.
        tools: Tool definitions for the template.
        on_token: Called with each token the worker lets through.
    """

    family: Family
    role: str
    prompt_tokens: int
    cached_tokens: int = 0
    priority: Priority = Priority.INTERACTIVE
    think: bool = False
    reasoning_budget: int | None = None
    task_id: str | None = None
    seed: int = 0
    cancel: threading.Event = field(default_factory=threading.Event)
    model: str = ""
    messages: tuple[dict[str, Any], ...] = ()
    tools: tuple[dict[str, Any], ...] = ()
    on_token: TokenSink | None = None


@dataclass
class _Counts:
    """Tokens seen in one stream."""

    reasoning: int = 0
    answer: int = 0
    paused_ms: float = 0.0
    prefill_ms: float = 0.0
    prompt_tokens: int = 0
    cached_tokens: int = 0
    recent: deque[str] = field(default_factory=lambda: deque(maxlen=LOOP_SPAN * LOOP_REPEATS))


class Worker:
    """Runs calls on the pool the arbiter holds."""

    def __init__(self, arbiter: Arbiter, batch_streams: int = 2) -> None:
        """Bind to the arbiter; ``batch_streams`` comes from the plan (8.8.5)."""
        if not 1 <= batch_streams <= LOCAL_CONCURRENCY_LIMIT:
            raise ValueError("batch_streams must be 1 to limits.local_concurrency")
        self.arbiter = arbiter
        self.engine = arbiter.engine
        self.batch_slots = threading.BoundedSemaphore(batch_streams)
        self.cond = threading.Condition()
        self.interactive = 0
        self.active = 0
        self.switching = False  # true while a mode switch waits or runs
        self.long_active = 0
        self.long_wait_s = LONG_WAIT_S

    def run(self, call: Call) -> list[CallRecord]:
        """Serve a call; returns one record per attempt (two when the loop guard retries)."""
        if call.prompt_tokens > self.arbiter.lock.context_for(call.family):
            raise ContextTooLong(f"{call.family} prompt is over its measured context target")
        long = call.prompt_tokens > LONG_CONTEXT
        with self.cond:
            # Decision 251: a second long request waits its turn instead of failing the job.
            if long and not self.cond.wait_for(lambda: not self.long_active, self.long_wait_s):
                raise ContextTooLong("only one request above 32k runs at a time")
            self.long_active += long
        try:
            return self._run(call)
        finally:
            with self.cond:
                self.long_active -= long
                self.cond.notify_all()

    def switch(
        self, mode: Mode, family: Family | None = None, wait_s: float = SWITCH_WAIT_S
    ) -> None:
        """Change the pool's mode without unloading a model in use.

        New calls wait. Going back to mode L stops batch calls; any other mode is refused while
        a call runs. A switch that fails half way returns the pool to mode L.

        Args:
            mode: The mode to enter.
            family: The specialist family, for mode S.
            wait_s: How long to wait for the running calls to stop.

        Raises:
            SwitchRefused: Another switch or a call is in the way, or the arbiter refuses.
        """
        with self.cond:
            if self.switching:
                raise SwitchRefused("a mode switch is already running")
            if mode is not Mode.L and self.active + self.interactive:
                raise SwitchRefused("a call is running")
            self.switching = True
            self.cond.notify_all()
            idle = self.cond.wait_for(lambda: not self.active, wait_s)
        try:  # without the lock: loading takes seconds, and streams need it to stop
            if not idle:
                raise SwitchRefused("a running call did not stop")
            self._enter(mode, family)
        finally:
            with self.cond:
                self.switching = False
                self.cond.notify_all()

    def _enter(self, mode: Mode, family: Family | None) -> None:
        """Enter a mode, and go back to mode L when a model does not load."""
        try:
            self.arbiter.enter(mode, family=family)
        except SwitchRefused:  # refused before anything was unloaded
            raise
        except Exception:
            self.arbiter.enter(Mode.L)
            raise

    def _run(self, call: Call) -> list[CallRecord]:
        """The attempt, and the loop guard's one retry."""
        first = self._attempt(call, call.seed)
        if first.stop_reason != "loop":
            return [first]
        return [first, self._attempt(call, call.seed + 1)]

    def _attempt(self, call: Call, seed: int) -> CallRecord:
        """One stream, start to stop, inside the right queue slot."""
        queued = time.perf_counter()
        if call.priority is Priority.INTERACTIVE:
            return self._interactive(call, seed, queued)
        with self.batch_slots:
            return self._stream(call, seed, queued)

    def _claim(self, call: Call) -> tuple[str, int]:
        """Find the call's model and count the call, so that no switch falls in between."""
        with self.cond:
            self.cond.wait_for(lambda: not self.switching)
            model = call.model or self.arbiter.serving_model(call.family)
            if model is None or model not in self.arbiter.state.loaded:
                raise NotLoaded(f"{call.family} waits for its batch window")
            self.active += 1
            return model, self.active

    def _end_window(self) -> None:
        """Bring the Owner's usual model back when a review window is open."""
        with self.cond:
            self.cond.wait_for(lambda: not self.switching)
        if self.arbiter.mode is Mode.S:
            with contextlib.suppress(SwitchRefused):  # the small model answers then
                self.switch(Mode.L)

    def _interactive(self, call: Call, seed: int, queued: float) -> CallRecord:
        """Owner chat: batch streams pause while it runs."""
        with self.cond:
            self.interactive += 1
        try:
            self._end_window()
            return self._stream(call, seed, queued)
        finally:
            with self.cond:
                self.interactive -= 1
                self.cond.notify_all()

    def _stream(self, call: Call, seed: int, queued: float) -> CallRecord:
        """Generate, enforcing caps, the loop guard, pause and preemption."""
        spec = SPECS[call.family]
        budget = spec.reasoning_ceiling if call.reasoning_budget is None else call.reasoning_budget
        think = call.think and budget > 0
        request = EngineRequest(
            call.prompt_tokens,
            call.cached_tokens,
            think,
            budget,
            seed=seed,
            messages=call.messages,
            tools=call.tools,
            max_tokens=spec.output_cap + (budget if think else 0) + 1,
            cache_key=call.task_id or "",
        )
        prefill_tokens = max(call.prompt_tokens - call.cached_tokens, 0)
        counts = _Counts()
        model, streams = self._claim(call)
        try:
            start = time.perf_counter()
            prefill_ms = self.engine.prefill_ms(model, prefill_tokens)
            stop = self._consume(call, model, request, (budget, spec.output_cap, counts))
        finally:
            with self.cond:
                self.active -= 1
                self.cond.notify_all()
        decode_ms = (time.perf_counter() - start) * 1000 - counts.paused_ms
        if counts.prompt_tokens:  # a real engine measured its own prefill (Token docstring)
            prefill_tokens = counts.prompt_tokens - counts.cached_tokens
            prefill_ms = counts.prefill_ms
            decode_ms -= prefill_ms
        return CallRecord(
            time=datetime.now(UTC).isoformat(timespec="seconds"),
            model=model,
            family=str(call.family),
            role=call.role,
            task_id=call.task_id,
            prompt_tokens=counts.prompt_tokens or call.prompt_tokens,
            cached_tokens=counts.cached_tokens if counts.prompt_tokens else call.cached_tokens,
            prefill_tokens=prefill_tokens,
            reasoning_tokens=counts.reasoning,
            answer_tokens=counts.answer,
            prefill_ms=prefill_ms,
            decode_ms=max(decode_ms, 0.0),
            queue_wait_ms=(start - queued) * 1000 + counts.paused_ms,
            streams=streams,
            stop_reason=stop,
            pool_mode=str(self.arbiter.mode),
        )

    def _consume(
        self, call: Call, model: str, request: EngineRequest, limits: tuple[int, int, _Counts]
    ) -> str:
        """Read tokens until a stop rule fires; returns the stop reason."""
        budget, cap, counts = limits
        attempt = request.seed - call.seed
        for token in self.engine.generate(model, request):
            if token.prompt_tokens:
                counts.prompt_tokens, counts.prefill_ms = token.prompt_tokens, token.prefill_ms
                counts.cached_tokens = token.cached_tokens
            if token.eos:
                return "finished"
            reason = self._interrupted(call, model, counts)
            if reason:
                return reason
            reason = _count(token, counts, budget, cap)
            if reason:
                return reason
            if call.on_token is not None:
                call.on_token(token, attempt)
        return "finished"

    def _interrupted(self, call: Call, model: str, counts: _Counts) -> str:
        """Pause for Owner chat, and stop when cancelled or preempted."""
        batch = call.priority is not Priority.INTERACTIVE
        if batch:
            paused = time.perf_counter()
            with self.cond:
                self.cond.wait_for(
                    lambda: self.interactive == 0 or call.cancel.is_set() or self.switching
                )
            counts.paused_ms += (time.perf_counter() - paused) * 1000
        if call.cancel.is_set():
            return "cancelled"
        if (batch and self.switching) or model not in self.arbiter.state.loaded:
            return "preempted"
        return ""


def _count(token: Token, counts: _Counts, budget: int, cap: int) -> str:
    """Count one token and apply the ceiling, the cap and the loop guard."""
    if token.reasoning:
        if counts.reasoning >= budget:
            return "cap"
        counts.reasoning += 1
        return ""
    counts.answer += 1
    if counts.answer > cap:
        counts.answer = cap
        return "cap"
    counts.recent.append(token.text)
    return "loop" if _looping(counts.recent) else ""


def _looping(recent: deque[str]) -> bool:
    """True when the last 128 tokens are one 32-token span repeated four times (8.8.2)."""
    if len(recent) < LOOP_SPAN * LOOP_REPEATS:
        return False
    tokens = list(recent)
    span = tokens[-LOOP_SPAN:]
    return all(tokens[i : i + LOOP_SPAN] == span for i in range(0, len(tokens), LOOP_SPAN))
