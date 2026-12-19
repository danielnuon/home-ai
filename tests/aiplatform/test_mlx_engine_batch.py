"""One end-to-end batch decode on the existing CPU fakes (R-64)."""

from typing import Any, ClassVar

from aiplatform.inference.engine import EngineRequest
from aiplatform.inference.mlx_engine import MlxLmEngine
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
