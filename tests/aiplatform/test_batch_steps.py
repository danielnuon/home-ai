"""Tests `_BatchSteps`: one batched stream read as mlx-lm steps, on a stand-in generator (R-64)."""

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


def test_reads_words_and_finish_reasons() -> None:
    """Each token comes back as its text and finish reason, the end token last."""
    steps, _, _ = reader((104, None), (105, None), (0, "stop"))
    got = list(steps)
    assert [s.text for s in got] == ["h", "i", ""]
    assert [s.finish_reason for s in got] == [None, None, "stop"]


def test_end_token_adds_no_text_and_flushes() -> None:
    """The end token is not detokenized, and the detokenizer is finalized after it."""
    steps, _, detok = reader((0, "stop"))
    assert next(steps).text == ""
    assert detok.finalized


def test_length_finish_keeps_its_token() -> None:
    """A stream cut by max_tokens keeps its last token's text."""
    steps, _, _ = reader((97, None), (98, "length"))
    got = list(steps)
    assert [s.text for s in got] == ["a", "b"]
    assert got[-1].finish_reason == "length"


def test_stays_ended_after_finish() -> None:
    """After the finish, the reader is exhausted for good."""
    steps, _, _ = reader((0, "stop"))
    next(steps)
    assert next(steps, None) is None
    assert next(steps, None) is None


def test_close_leaves_the_batch_once() -> None:
    """Closing mid-stream removes the sequence; a second close does nothing more."""
    steps, gen, _ = reader((97, None), (98, None), (0, "stop"))
    next(steps)
    steps.close()
    steps.close()
    assert gen.removed == [0]


def test_is_its_own_iterator() -> None:
    """iter() returns the reader itself, as the engine expects of mlx-lm's steps."""
    steps, _, _ = reader((0, "stop"))
    assert iter(steps) is steps


def test_finished_and_closed_reader_does_not_touch_the_driver() -> None:
    """After its finish and close, the reader ends without asking the driver again."""
    steps, _, _ = reader((0, "stop"))
    next(steps)
    steps.close()
    assert next(steps, None) is None
