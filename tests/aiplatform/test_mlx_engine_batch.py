"""One end-to-end batch decode on the existing CPU fakes (R-64)."""

from typing import Any, ClassVar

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

    def make_sampler(self, temp: float) -> Any:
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
