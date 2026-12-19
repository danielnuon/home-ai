"""Tests for BatchDriver in aiplatform.inference.mlx_batch."""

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


def test_add_returns_sequential_ids_and_inserts() -> None:
    """Add returns 0 then 1, and gen.inserted[0] matches the call args."""
    gen = FakeGen([[11, 12, 0], [21, 22, 0]])
    driver = BatchDriver(gen)
    cache = ["c"]
    sampler = object()
    sid0 = driver.add(7, cache, 5, sampler)
    assert sid0 == 0
    assert gen.inserted[0] == {
        "prompts": [[7]],
        "max_tokens": [5],
        "caches": [cache],
        "samplers": [sampler],
    }
    sid1 = driver.add(8, cache, 3, sampler)
    assert sid1 == 1


def test_add_max_tokens_zero_raises() -> None:
    """Add with max_tokens=0 raises ValueError and inserts nothing."""
    gen = FakeGen([[1]])
    driver = BatchDriver(gen)
    with pytest.raises(ValueError):
        driver.add(7, ["c"], 0, object())
    assert gen.inserted == []


def test_two_streams_one_step_buffers_one_token_each() -> None:
    """Two streams, one step(): each buffer holds exactly one token, the right one."""
    gen = FakeGen([[11, 12, 0], [21, 22, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    driver.step()
    assert len(driver.streams[0].buffer) == 1
    assert len(driver.streams[1].buffer) == 1
    assert driver.streams[0].buffer[0] == BatchToken(11)
    assert driver.streams[1].buffer[0] == BatchToken(21)


def test_stream_ends_with_stop_token() -> None:
    """Stream 0 ends with BatchToken(0, "stop"), is done, and uid is removed."""
    gen = FakeGen([[11, 12, 0], [21, 22, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    driver.step()
    driver.step()
    driver.step()
    assert driver.streams[0].buffer[-1] == BatchToken(0, "stop")
    assert driver.streams[0].done is True
    assert 0 not in driver.by_uid


def test_max_tokens_two_script_three_ends_length() -> None:
    """max_tokens=2 with script [5, 6, 7]: the buffer ends BatchToken(6, 'length')."""
    gen = FakeGen([[5, 6, 7]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 2, object())
    driver.step()
    driver.step()
    assert driver.streams[0].buffer[-1] == BatchToken(6, "length")


def test_live_counts_streams() -> None:
    """Live is 2 after two adds, 1 after one finishes, 0 after both."""
    gen = FakeGen([[1, 0], [2, 3, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    assert driver.live == 2
    driver.step()
    assert driver.live == 2
    driver.step()
    assert driver.live == 1
    driver.step()
    assert driver.live == 0


def test_unknown_uid_response_ignored() -> None:
    """A response for an unknown uid is ignored; stream 0's buffer stays empty."""
    gen = FakeGen([[11, 12, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.by_uid.pop(0)
    driver.step()
    assert len(driver.streams[0].buffer) == 0


def test_step_failure_marks_all_done() -> None:
    """gen.fail RuntimeError: step() raises, driver.error set, all done, live 0."""
    gen = FakeGen([[1, 2, 0], [3, 4, 0]])
    gen.fail = RuntimeError("boom")
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    with pytest.raises(RuntimeError, match="boom"):
        driver.step()
    assert driver.error is gen.fail
    assert driver.streams[0].done is True
    assert driver.streams[1].done is True
    assert driver.live == 0


def test_buffers_keep_order_over_several_steps() -> None:
    """Stream 0 with script [1, 2, 3, 0] stepped 4 times holds tokens [1, 2, 3, 0] in order."""
    gen = FakeGen([[1, 2, 3, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    for _ in range(4):
        driver.step()
    tokens = [t.token for t in driver.streams[0].buffer]
    assert tokens == [1, 2, 3, 0]


def test_unknown_uid_does_not_stop_routing_the_rest() -> None:
    """A closed stream's response is skipped, and later responses in the step still route."""
    gen = FakeGen([[11, 0], [21, 0]])
    driver = BatchDriver(gen)
    driver.add(7, ["c"], 5, object())
    driver.add(8, ["c"], 5, object())
    driver.by_uid.pop(0)
    driver.step()
    assert list(driver.streams[1].buffer) == [BatchToken(21)]
