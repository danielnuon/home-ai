"""Batched decode for the MLX worker (R-64, spec 8.8.5): many streams, one read of the weights.

Before this, concurrent streams took turns on the engine's one MLX thread, one single-stream
step each, so two coding-agent runs got about 50 tok/s together against about 30 alone, and a
third run only waited (decision 229). mlx-lm's ``BatchGenerator`` decodes every live stream in
one forward pass. `BatchDriver` puts it behind the engine:

- **One thread.** Every method runs on the engine's MLX thread (`mlx_engine`), like every other
  MLX call; the driver starts no thread of its own.
- **Pull, not push.** A stream's reader calls `BatchDriver.take`; when that stream has nothing
  buffered, ``take`` runs one batch step, which buffers a token for every live stream. So the
  batch moves only while someone reads, and needs no driver loop.
- **Pause.** The worker pauses a batch stream for Owner chat by not reading it (8.5). Its tokens
  then wait in its buffer while the batch keeps decoding; the buffer is bounded by the stream's
  ``max_tokens``. Taking a paused stream out of the batch is a later step, only if the 2/3/4
  stream measurement shows Owner chat slowed past its target.
- **Prompt caches.** The engine prefills each prompt from its session copy as before (8.5) and
  adds the stream with that cache and the prompt's last token, so the batch only decodes.
- **Failure.** A step that raises marks every live stream failed; each reader's next ``take``
  raises that error, so no reader waits forever.

The generator is passed in (``BatchGenerator`` on the Mac, a stand-in in tests), so this module
imports no MLX. Queue tasks mb1 and mb2 write the bodies; mb3 wires the engine to the driver.
"""

from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BatchToken:
    """One generated token of one stream.

    ``finish`` is None while the stream goes on, else mlx-lm's reason: ``"stop"`` (an end
    token, which is the token itself) or ``"length"`` (its ``max_tokens`` reached).
    """

    token: int
    finish: str | None = None


@dataclass
class _Stream:
    """A stream's state in the driver, kept by its stream id (stable for its whole life)."""

    uid: int
    """Its uid in the generator."""
    buffer: deque[BatchToken] = field(default_factory=deque)
    done: bool = False
    """It has finished (its last token is buffered) or failed."""


class BatchDriver:
    """Continuous batching on one loaded model, driven by its streams' readers.

    The generator must offer, as mlx-lm 0.32.2's ``BatchGenerator`` does:

    - ``insert(prompts, max_tokens, caches, samplers=...) -> list[int]``: one uid per prompt;
    - ``next() -> (prompt_responses, generation_responses)``: one step; each generation
      response has ``uid``, ``token`` (int) and ``finish_reason`` (None, "stop" or "length");
    - ``remove(uids)``: take sequences out of the batch.
    """

    def __init__(self, generator: Any) -> None:
        """Drive ``generator``; no stream yet."""
        self.gen = generator
        self.streams: dict[int, _Stream] = {}
        self.by_uid: dict[int, int] = {}
        """Stream id by generator uid, for routing a step's responses."""
        self.next_id = 0
        self.error: BaseException | None = None
        """The exception that failed the batch, kept for each stream's next ``take``."""

    def add(self, last_token: int, cache: list[Any], max_tokens: int, sampler: Any) -> int:
        """Start a stream whose ``cache`` already holds its whole prompt but ``last_token``.

        Inserts ``[[last_token]]`` with ``max_tokens=[max_tokens]``, ``caches=[cache]`` and
        ``samplers=[sampler]``, records the stream under a new id (0, 1, 2, ... in order of
        adding) and maps the generator's uid to it.

        Args:
            last_token: The prompt's last token id; generation starts from it.
            cache: The prefilled prompt cache, one entry per layer.
            max_tokens: The most tokens the stream may generate (at least 1).
            sampler: The stream's sampler; streams sharing one object sample in one call.

        Returns:
            int: The stream id, for `take` and `close`.

        Raises:
            ValueError: When ``max_tokens`` is under 1.
        """
        if max_tokens < 1:
            raise ValueError("max_tokens must be at least 1")
        uids = self.gen.insert([[last_token]], [max_tokens], [cache], samplers=[sampler])
        uid = uids[0]
        sid = self.next_id
        self.streams[sid] = _Stream(uid=uid)
        self.by_uid[uid] = sid
        self.next_id += 1
        return sid

    def step(self) -> None:
        """Run one generator step and buffer each response on its stream.

        A response whose uid maps to no stream (closed meanwhile) is dropped. A response with a
        ``finish_reason`` marks its stream done and unmaps its uid (mlx-lm has already removed
        the finished sequence from the batch). Prompt responses are ignored. If ``next()``
        raises, the exception is kept in ``error``, every stream is marked done, and it is
        raised again.
        """
        try:
            _, responses = self.gen.next()
        except BaseException as exc:
            self.error = exc
            for s in self.streams.values():
                s.done = True
            raise
        for r in responses:
            sid = self.by_uid.get(r.uid)
            if sid is None:
                continue
            self.streams[sid].buffer.append(BatchToken(int(r.token), r.finish_reason))
            if r.finish_reason is not None:
                self.streams[sid].done = True
                del self.by_uid[r.uid]

    @property
    def live(self) -> int:
        """Streams added and not yet done or closed."""
        return sum(1 for s in self.streams.values() if not s.done)

    def take(self, stream: int) -> list[BatchToken]:
        """The stream's buffered tokens, oldest first, emptying its buffer.

        If the buffer is empty and the stream is not done, runs `step` until it holds at least
        one token or the stream is done. A done stream with an empty buffer returns ``[]``.

        Args:
            stream: A stream id from `add`.

        Returns:
            list[BatchToken]: At least one token unless the stream is done; the last token of a
            finished stream carries its ``finish``.

        Raises:
            KeyError: For a stream never added or already closed.
            BaseException: When the batch failed and this stream's buffer is empty.
        """  # noqa: DOC503 KeyError comes from the dict lookup; BaseException is self.error
        s = self.streams[stream]
        while not s.buffer and not s.done:
            self.step()
        if not s.buffer and self.error is not None:
            raise self.error
        result = list(s.buffer)
        s.buffer.clear()
        return result

    def close(self, stream: int) -> None:
        """Forget a stream; if it is still in the batch, ``remove([uid])`` it first.

        Safe to call twice and on a finished or failed stream (then nothing is removed).

        Args:
            stream: A stream id from `add`.
        """
        s = self.streams.pop(stream, None)
        if s is None:
            return
        if not s.done:
            self.gen.remove([s.uid])
            del self.by_uid[s.uid]
