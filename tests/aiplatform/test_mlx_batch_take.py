"""Tests for BatchDriver.take and close (R-64, mb2)."""

from types import SimpleNamespace
from typing import Any

import pytest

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


def test_take_fresh_stream_returns_one_token() -> None:
    """Take on a fresh stream runs steps and returns one token."""
    gen = FakeGen([[11, 12, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    tokens = driver.take(0)
    assert len(tokens) == 1
    assert tokens[0] == BatchToken(11)


def test_take_second_stream_uses_buffer() -> None:
    """Two streams: take(0) steps once, take(1) returns buffered token without stepping."""
    gen = FakeGen([[11, 12, 0], [21, 22, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    driver.take(0)
    live_before = len(gen.live[1])
    tokens = driver.take(1)
    live_after = len(gen.live[1])
    assert live_before == live_after
    assert len(tokens) == 1
    assert tokens[0] == BatchToken(21)


def test_slow_stream_returns_buffered_tokens() -> None:
    """A slow stream returns all 3 buffered tokens in order after 3 steps on the other stream."""
    gen = FakeGen([[11, 12, 13, 14, 0], [21, 22, 23, 24, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    driver.take(0)
    driver.take(0)
    driver.take(0)
    tokens = driver.take(1)
    assert len(tokens) == 3
    assert tokens[0] == BatchToken(21)
    assert tokens[1] == BatchToken(22)
    assert tokens[2] == BatchToken(23)


def test_take_finished_stream_returns_rest_then_empty() -> None:
    """A finished stream: take returns the rest ending with stop, then [] without stepping."""
    gen = FakeGen([[11, 0], [21, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    tokens = driver.take(0)
    assert len(tokens) == 1
    assert tokens[0] == BatchToken(11)
    tokens2 = driver.take(0)
    assert len(tokens2) == 1
    assert tokens2[0] == BatchToken(0, "stop")
    tokens3 = driver.take(0)
    assert tokens3 == []


def test_take_unknown_id_raises_keyerror() -> None:
    """Take on an id never added raises KeyError; so does take after close."""
    gen = FakeGen([[11, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    with pytest.raises(KeyError):
        driver.take(99)
    driver.close(0)
    with pytest.raises(KeyError):
        driver.take(0)


def test_close_live_stream_calls_remove() -> None:
    """Close on a live stream calls gen.remove once and live drops by 1; second close is a no-op."""
    gen = FakeGen([[11, 12, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    uid = driver.streams[0].uid
    live_before = driver.live
    driver.close(0)
    assert gen.removed == [uid]
    assert driver.live == live_before - 1
    driver.close(0)
    assert gen.removed == [uid]


def test_close_finished_stream_does_not_call_remove() -> None:
    """Close on a finished stream does not call remove."""
    gen = FakeGen([[11, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.take(0)
    driver.take(0)
    assert driver.streams[0].done
    driver.close(0)
    assert gen.removed == []


def test_take_error_on_empty_buffer() -> None:
    """After gen.fail, take on a stream with a buffered token gets it; the other raises."""
    gen = FakeGen([[11, 12, 0], [21, 22, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    driver.step()
    tokens0 = driver.take(0)
    assert len(tokens0) == 1
    assert tokens0[0] == BatchToken(11)
    gen.fail = RuntimeError("boom")
    tokens1 = driver.take(1)
    assert len(tokens1) == 1
    assert tokens1[0] == BatchToken(21)
    with pytest.raises(RuntimeError, match="boom"):
        driver.take(0)


def test_interleaving_streams() -> None:
    """Streams with scripts [1,2,0] and [5,0] read alternately, giving correct tokens."""
    gen = FakeGen([[1, 2, 0], [5, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    t0 = driver.take(0)
    t1 = driver.take(1)
    t0b = driver.take(0)
    t1b = driver.take(1)
    t0c = driver.take(0)
    t1c = driver.take(1)
    all_t0 = t0 + t0b + t0c
    all_t1 = t1 + t1b + t1c
    assert [t.token for t in all_t0] == [1, 2, 0]
    assert [t.token for t in all_t1] == [5, 0]
    assert driver.live == 0


def test_buffered_token_comes_before_the_batch_error() -> None:
    """After the batch fails, a stream still gets the token it had buffered, then the error."""
    gen = FakeGen([[11, 12, 0], [21, 22, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    driver.take(0)  # one step: stream 1 now holds 21
    gen.fail = RuntimeError("boom")
    with pytest.raises(RuntimeError, match="boom"):
        driver.take(0)
    assert driver.take(1) == [BatchToken(21)]
    with pytest.raises(RuntimeError, match="boom"):
        driver.take(1)
