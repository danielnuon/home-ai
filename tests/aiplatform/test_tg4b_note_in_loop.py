"""The note with the date and saved notes, in the chat loop (spec v2 §22.5)."""

from datetime import UTC, datetime
from typing import Any

from aiplatform.pipeline_engine.lead_loop import TurnRequest
from aiplatform.pipeline_engine.model import ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.standin import StandInEngine, StandInOptions, build_standin

NOW = datetime(2031, 5, 6, 12, 0, tzinfo=UTC)


class Script:
    """A model that says "ok" and keeps its prompts."""

    def __init__(self) -> None:
        """Nothing seen yet."""
        self.seen: list[Prompt] = []

    def reply(self, prompt: Prompt, stream: Stream) -> ModelReply:
        """Answer one prompt."""
        self.seen.append(prompt)
        return ModelReply(text="ok")


def say(engine: StandInEngine, text: str, **facts: Any) -> tuple[Prompt, str]:
    """Send one message in a new chat; the first prompt and the chat's id."""
    model = Script()
    engine.loop.model = model
    thread = engine.store.open_thread("atlas", "t", **facts)
    _, _, done = engine.loop.submit(TurnRequest(thread, text))
    done.result(timeout=10)
    return model.seen[0], thread


def test_the_note_has_the_date() -> None:
    """The year of the clock, and no saved note when there is none."""
    prompt, _ = say(build_standin(StandInOptions(clock=lambda: NOW)), "hello")
    assert "2031" in prompt.note
    assert "remember" not in prompt.note


def test_a_failing_memory_still_gives_the_date() -> None:
    """Saved notes that can't be read never stop a reply."""
    engine = build_standin(StandInOptions(clock=lambda: NOW))

    def broken(_thread: dict[str, Any]) -> list[dict[str, Any]]:
        raise RuntimeError("marker-zebra")

    engine.loop.saved_notes = broken
    prompt, _ = say(engine, "hello")
    assert "2031" in prompt.note
    assert "zebra" not in prompt.note


def test_a_lower_detail_level_gets_no_saved_notes() -> None:
    """Saved notes are for Brain, never for a front end that may show less."""
    engine = build_standin(StandInOptions(clock=lambda: NOW))
    engine.loop.saved_notes = lambda _thread: [
        {"text": "Likes window seats", "status": "active", "pinned": 1}
    ]
    thread = {"id": "t"}
    assert "window seats" in engine.loop._note(thread, "full", "hello")
    assert "window seats" not in engine.loop._note(thread, "summary", "hello")
