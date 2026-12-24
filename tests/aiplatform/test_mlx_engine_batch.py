"""One end-to-end batch decode on the existing CPU fakes (R-64)."""

from typing import Any, ClassVar

import pytest

from aiplatform.inference.engine import EngineRequest
from aiplatform.inference.mlx_engine import MlxLmEngine, _BatchSteps
from tests.aiplatform.test_batch_steps import Detok, Gen
from tests.aiplatform.test_inference_engine_service import FakeLm, FakeTokenizer, fake_mx


class Tok(FakeTokenizer):
    """Tokenizer with eos_token_ids and a detokenizer property."""

    eos_token_ids: ClassVar[list[int]] = [0]

    @property
    def detokenizer(self) -> Detok:
        """Return a fresh Detok instance."""
        return Detok()


class BatchLm(FakeLm):
    """Fake mlx-lm that drives a scripted Gen in batch mode."""

    def __init__(self) -> None:
        """Initialize per-instance state."""
        super().__init__()
        self.calls = 0
        self.gen = Gen([(104, None), (105, None), (0, "stop")])

    def load(self, path: str) -> tuple[str, Tok]:
        """Return the path and a Tok instance."""
        return path, Tok()

    def make_sampler(self, temp: float, **_kwargs: Any) -> Any:
        """Return a dummy sampler object."""
        return object()

    def batch_generator(self, model: str, tokenizer: Any) -> Gen:
        """Return the scripted generator and count the call."""
        self.calls += 1
        return self.gen


def chat(seed: int = 0) -> EngineRequest:
    """Build a simple chat request."""
    return EngineRequest(
        prompt_tokens=0,
        messages=({"role": "user", "content": "hi"},),
        max_tokens=10,
        cache_key="s1",
        seed=seed,
    )


def setup_engine(batch: bool = True) -> tuple:
    """Create a batch engine with a BatchLm and load model 'm'."""
    lm = BatchLm()
    engine = MlxLmEngine(
        {"m": "m"},
        mlx=fake_mx(),
        mlx_lm=lm,
        batch=batch,
    )
    engine.load("m", 1)
    return engine, lm


def test_engine_default_is_unbatched() -> None:
    """Default engine is unbatched: batch=False, stream generate, no batch calls."""
    lm = BatchLm()
    engine = MlxLmEngine({"m": "m"}, mlx=fake_mx(), mlx_lm=lm)
    assert engine.batch is False
    engine.load("m", 1)
    tokens = list(engine.generate("m", chat()))
    joined = "".join(t.text for t in tokens)
    assert joined == lm.reply
    assert lm.calls == 0


def test_batch_decode() -> None:
    """One end-to-end batch decode: text is 'hi', final eos, one call."""
    engine, lm = setup_engine()
    tokens = list(engine.generate("m", chat()))
    joined = "".join(t.text for t in tokens)
    final_eos = tokens[-1].eos
    assert joined == "hi"
    assert final_eos is True
    assert lm.calls == 1


def test_batch_generator_reuse() -> None:
    """Refill scripts before a second chat and verify the generator is reused (one call)."""
    engine, lm = setup_engine()
    # First chat completes the script
    tokens1 = list(engine.generate("m", chat()))
    assert "".join(t.text for t in tokens1) == "hi"
    # Refill the generator scripts for a second chat
    lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
    # Second chat
    tokens2 = list(engine.generate("m", chat()))
    assert "".join(t.text for t in tokens2) == "hi"
    # The batch generator was created once and reused
    assert lm.calls == 1


def test_stream_close_removes_uid() -> None:
    """After next() on a new stream, close() removes uid 0 from live and records it in removed."""
    engine, lm = setup_engine()
    # Run a chat to create the driver
    list(engine.generate("m", chat()))
    # Refill the scripts for a new stream
    lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
    # Add a new stream (uid 0 in the generator)
    loaded = engine.models["m"]
    stream_id = loaded.driver.add(0, ["cache"], 10, object())
    # Take one token so the stream is active
    steps = _BatchSteps(loaded.driver, stream_id, Detok())
    next(steps)
    # Close the stream
    steps.close()
    # uid 0 should be removed from live and recorded in removed
    assert 0 not in lm.gen.live
    assert 0 in lm.gen.removed


def test_unload_calls_gen_close() -> None:
    """With a Mock at lm.gen.close, unload('m') calls it once."""
    from unittest.mock import Mock

    engine, lm = setup_engine()
    # Run a chat to create a driver with a gen
    list(engine.generate("m", chat()))
    # Replace gen.close with a mock
    close_mock = Mock()
    lm.gen.close = close_mock
    # Unload the model
    engine.unload("m")
    # The mock should have been called once
    assert close_mock.call_count == 1


def test_non_batch_uses_stream_generate() -> None:
    """With batch=False the full output is lm.reply and lm.calls is 0."""
    engine, lm = setup_engine(batch=False)
    tokens = list(engine.generate("m", chat()))
    joined = "".join(t.text for t in tokens)
    assert joined == lm.reply
    assert lm.calls == 0


def test_sampler_identity_greedy_vs_seeded() -> None:
    """Greedy calls share one sampler; a seeded call uses a different one."""
    from unittest.mock import patch

    engine, lm = setup_engine()
    # First greedy chat (seed=0)
    lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
    list(engine.generate("m", chat(seed=0)))
    # Second greedy chat (seed=0)
    lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
    list(engine.generate("m", chat(seed=0)))
    # Seeded chat (seed=3)
    lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
    list(engine.generate("m", chat(seed=3)))
    # Patch insert to capture samplers from all three calls
    with patch.object(lm.gen, "insert", wraps=lm.gen.insert) as mock_insert:
        # Refill scripts for a fresh set of three calls
        lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
        list(engine.generate("m", chat(seed=0)))
        lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
        list(engine.generate("m", chat(seed=0)))
        lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
        list(engine.generate("m", chat(seed=3)))
        # Each insert call receives samplers as a list with one member
        samplers = [call[1]["samplers"][0] for call in mock_insert.call_args_list]
        # The two greedy calls share one sampler by identity
        assert samplers[0] is samplers[1]
        # The seeded call uses a different sampler
        assert samplers[2] is not samplers[0]


def test_batch_insert_args_greedy_and_default_max_tokens() -> None:
    """Capture gen.insert calls: last token [[31]], exact max_tokens lists, non-None samplers."""
    from unittest.mock import patch

    engine, lm = setup_engine()
    # Monkeypatch _prompt_ids to return a known sequence ending in 31
    engine._prompt_ids = lambda *a: [9, 17, 31]
    # Patch insert to capture all calls
    with patch.object(lm.gen, "insert", wraps=lm.gen.insert) as mock_insert:
        # Patch make_sampler to record calls
        sampler_calls: list[float] = []
        orig_make_sampler = lm.make_sampler

        def record_sampler(temp: float) -> Any:
            sampler_calls.append(temp)
            return orig_make_sampler(temp)

        lm.make_sampler = record_sampler
        # Refill scripts for a fresh set of calls
        lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
        # Greedy request with max_tokens=10
        list(
            engine.generate(
                "m",
                EngineRequest(
                    prompt_tokens=0,
                    messages=({"role": "user", "content": "hi"},),
                    max_tokens=10,
                    cache_key="s1",
                    seed=0,
                ),
            )
        )
        # Default zero max_tokens request (should get 2048)
        lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
        list(
            engine.generate(
                "m",
                EngineRequest(
                    prompt_tokens=0,
                    messages=({"role": "user", "content": "hi"},),
                    max_tokens=0,
                    cache_key="s2",
                    seed=0,
                ),
            )
        )
        # Each insert call receives prompts, max_tokens, caches, samplers
        insert_calls = mock_insert.call_args_list
        assert len(insert_calls) == 2
        # First call: last token nested as [[31]], max_tokens=[10]
        first_args = insert_calls[0][0]
        first_kwargs = insert_calls[0][1]
        assert first_args[0] == [[31]]
        assert first_args[1] == [10]
        assert first_kwargs["samplers"][0] is not None
        # Second call: last token nested as [[31]], max_tokens=[2048]
        second_args = insert_calls[1][0]
        second_kwargs = insert_calls[1][1]
        assert second_args[0] == [[31]]
        assert second_args[1] == [2048]
        assert second_kwargs["samplers"][0] is not None
        # Greedy sampler is reused (same object)
        assert first_kwargs["samplers"][0] is second_kwargs["samplers"][0]
        # make_sampler was called with 0.0 for greedy (once for first, reused for second)
        assert sampler_calls == [0.0]


def test_batch_insert_args_seeded_sampler_shared() -> None:
    """Seeded requests share one sampler with the coding settings; greedy keeps its own."""
    from unittest.mock import patch

    engine, lm = setup_engine()
    # Monkeypatch _prompt_ids to return a known sequence ending in 31
    engine._prompt_ids = lambda *a: [9, 17, 31]
    # Patch insert to capture all calls
    with patch.object(lm.gen, "insert", wraps=lm.gen.insert) as mock_insert:
        # Patch make_sampler to record calls
        sampler_calls: list[dict[str, float]] = []
        orig_make_sampler = lm.make_sampler

        def record_sampler(**kwargs: float) -> Any:
            sampler_calls.append(kwargs)
            return orig_make_sampler(**kwargs)

        lm.make_sampler = record_sampler
        # Refill scripts for a fresh set of calls
        lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
        # Greedy request (seed=0 means no seed, so greedy)
        list(
            engine.generate(
                "m",
                EngineRequest(
                    prompt_tokens=0,
                    messages=({"role": "user", "content": "hi"},),
                    max_tokens=10,
                    cache_key="s1",
                    seed=0,
                ),
            )
        )
        # Seeded request (seed=3)
        lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
        list(
            engine.generate(
                "m",
                EngineRequest(
                    prompt_tokens=0,
                    messages=({"role": "user", "content": "hi"},),
                    max_tokens=10,
                    cache_key="s2",
                    seed=3,
                ),
            )
        )
        # Another seeded request (seed=5)
        lm.gen.scripts = [[(104, None), (105, None), (0, "stop")]]
        list(
            engine.generate(
                "m",
                EngineRequest(
                    prompt_tokens=0,
                    messages=({"role": "user", "content": "hi"},),
                    max_tokens=10,
                    cache_key="s3",
                    seed=5,
                ),
            )
        )
        insert_calls = mock_insert.call_args_list
        assert len(insert_calls) == 3
        assert sampler_calls == [{"temp": 0.0}, {"temp": 0.6, "top_p": 0.95, "top_k": 20}]
        # Each insert call receives prompts, max_tokens, caches, samplers
        first_args = insert_calls[0][0]
        first_kwargs = insert_calls[0][1]
        second_args = insert_calls[1][0]
        second_kwargs = insert_calls[1][1]
        third_args = insert_calls[2][0]
        third_kwargs = insert_calls[2][1]
        # All have last token [[31]]
        assert first_args[0] == [[31]]
        assert second_args[0] == [[31]]
        assert third_args[0] == [[31]]
        # All have max_tokens=[10]
        assert first_args[1] == [10]
        assert second_args[1] == [10]
        assert third_args[1] == [10]
        # Greedy sampler is non-None
        assert first_kwargs["samplers"][0] is not None
        assert first_kwargs["samplers"][0] is not second_kwargs["samplers"][0]
        assert second_kwargs["samplers"][0] is not None
        # Seeded requests share one sampler, so the batch samples them in one call
        assert second_kwargs["samplers"][0] is third_kwargs["samplers"][0]
        assert second_kwargs["samplers"][0] is not first_kwargs["samplers"][0]
        assert third_kwargs["samplers"][0] is not first_kwargs["samplers"][0]


class FailingGen(Gen):
    """A Gen that raises on next() or close() and counts close calls."""

    def __init__(
        self,
        *scripts: list[tuple[int, str | None]],
        raise_next: bool = False,
        raise_close: bool = False,
    ) -> None:
        """Initialize with scripts and failure flags."""
        super().__init__(*scripts)
        self.raise_next = raise_next
        self.raise_close = raise_close
        self.close_count = 0

    def next(self) -> tuple[list[Any], list[Any]]:
        """One response per live sequence, or raise MemoryError."""
        if self.raise_next:
            raise MemoryError("oom")
        return super().next()

    def close(self) -> None:
        """Count close calls, or raise RuntimeError."""
        self.close_count += 1
        if self.raise_close:
            raise RuntimeError("close failed")


class FailingBatchLm(FakeLm):
    """Fake mlx-lm that returns a new FailingGen on each batch_generator call."""

    def __init__(self, first_raise_next: bool = False, first_raise_close: bool = False) -> None:
        """Initialize per-instance state."""
        super().__init__()
        self.gens: list[FailingGen] = []
        self.first_raise_next = first_raise_next
        self.first_raise_close = first_raise_close
        self._call_count = 0

    def load(self, path: str) -> tuple[str, Tok]:
        """Return the path and a Tok instance."""
        return path, Tok()

    def make_sampler(self, temp: float, **_kwargs: Any) -> Any:
        """Return a dummy sampler object."""
        return object()

    def batch_generator(self, model: str, tokenizer: Any) -> FailingGen:
        """Return a new FailingGen and track it."""
        raise_next = self.first_raise_next and self._call_count == 0
        raise_close = self.first_raise_close and self._call_count == 0
        gen = FailingGen(
            [(104, None), (105, None), (0, "stop")], raise_next=raise_next, raise_close=raise_close
        )
        self.gens.append(gen)
        self._call_count += 1
        return gen


def test_batch_failed_driver_raises_and_recovers() -> None:
    """First generator's next raises MemoryError; second chat recovers with a new generator."""
    lm = FailingBatchLm(first_raise_next=True)
    engine = MlxLmEngine(
        {"m": "m"},
        mlx=fake_mx(),
        mlx_lm=lm,
        batch=True,
    )
    engine.load("m", 1)
    # First chat: the generator's next raises MemoryError
    with pytest.raises(MemoryError, match="oom"):
        list(engine.generate("m", chat()))
    # Second chat: a new generator is created, succeeds
    tokens2 = list(engine.generate("m", chat()))
    joined = "".join(t.text for t in tokens2)
    assert joined == "hi"
    # Two generators were made
    assert len(lm.gens) == 2
    # The first generator's close was called once
    assert lm.gens[0].close_count == 1


def test_batch_failed_driver_close_raises_and_recovers() -> None:
    """First generator's close raises RuntimeError; second chat still recovers."""
    lm = FailingBatchLm(first_raise_next=True, first_raise_close=True)
    engine = MlxLmEngine(
        {"m": "m"},
        mlx=fake_mx(),
        mlx_lm=lm,
        batch=True,
    )
    engine.load("m", 1)
    # First chat: the generator's next raises MemoryError
    with pytest.raises(MemoryError, match="oom"):
        list(engine.generate("m", chat()))
    # Second chat: a new generator is created, succeeds
    tokens2 = list(engine.generate("m", chat()))
    joined = "".join(t.text for t in tokens2)
    assert joined == "hi"
    # Two generators were made
    assert len(lm.gens) == 2
    # The first generator's close was called once (suppressed the RuntimeError)
    assert lm.gens[0].close_count == 1


def test_batch_no_failure_reuses_generator() -> None:
    """No failure: two chats use one generator, close is never called."""
    lm = FailingBatchLm()
    engine = MlxLmEngine(
        {"m": "m"},
        mlx=fake_mx(),
        mlx_lm=lm,
        batch=True,
    )
    engine.load("m", 1)
    # First chat completes the script
    tokens1 = list(engine.generate("m", chat()))
    assert "".join(t.text for t in tokens1) == "hi"
    # Refill the generator scripts for a second chat
    lm.gens[0].scripts = [[(104, None), (105, None), (0, "stop")]]
    # Second chat
    tokens2 = list(engine.generate("m", chat()))
    assert "".join(t.text for t in tokens2) == "hi"
    # Only one generator was made and reused
    assert len(lm.gens) == 1
    # close was never called
    assert lm.gens[0].close_count == 0
