"""A saved message keeps waiting while the model can't answer (decision 270)."""

import pytest

from aiplatform.inference.router import Deferred
from aiplatform.inference.worker import ContextTooLong, EngineFailed, EngineUnavailable
from aiplatform.pipeline_engine.lead_loop import TurnRequest
from aiplatform.pipeline_engine.model import ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.standin import StandInOptions, build_standin

WAIT = 5


class Faulty:
    """A model that raises its faults one by one, then answers."""

    def __init__(self, *faults: Exception) -> None:
        """Keep the faults in order."""
        self.faults = list(faults)

    def reply(self, prompt: Prompt, stream: Stream | None = None) -> ModelReply:
        """Raise the next fault, or answer."""
        _ = prompt, stream
        if self.faults:
            raise self.faults.pop(0)
        return ModelReply("Fine.")


@pytest.mark.parametrize(
    "fault",
    [
        EngineUnavailable("not running"),
        EngineFailed("broke"),
        ContextTooLong("too long"),
        Deferred("busy"),
    ],
    ids=lambda fault: type(fault).__name__,
)
def test_a_message_waits_until_the_model_answers_again(fault: Exception) -> None:
    """Else every saved message is spent on the same notice."""
    parts = build_standin(StandInOptions(words=Faulty(fault)))
    thread = parts.store.open_thread("atlas", "test")
    parts.loop.later.add(thread, "Saved")
    told = parts.loop.run(TurnRequest(thread, "First"))
    assert told.state == "done"
    assert str(fault) in told.text
    assert [m.text for m in parts.loop.later.waiting(thread)] == ["Saved"]

    assert parts.loop.run(TurnRequest(thread, "Again")).text == "Fine."
    parts.loop.close()
    assert parts.loop.later.waiting(thread) == []
    said = [(t.author, t.text) for t in parts.store.turns(thread)]
    assert said[-2:] == [("owner", "Saved"), ("lead", "Fine.")]
