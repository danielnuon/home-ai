"""Offer calc.run and chats.search in chat (spec v2 §22.5).

Uses the Script and standin helpers from test_wl11_chat_lookup.py.
"""

import json
from typing import Any

from aiplatform.pipeline_engine.lead_loop import TurnRequest
from aiplatform.pipeline_engine.model import ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.standin import StandInEngine, StandInOptions, build_standin
from aiplatform.pipeline_engine.steps import WORDS
from aiplatform.pipeline_engine.tools import LEAD_TOOLS


class Script:
    """A model that gives prepared answers and keeps a copy of what it was shown."""

    def __init__(self, *steps: ModelReply) -> None:
        """Answers are given in turn."""
        self.steps = list(steps)
        self.seen: list[dict[str, Any]] = []

    def reply(self, prompt: Prompt, stream: Stream) -> ModelReply:
        """Answer one prompt, streaming the words letter by letter when the step says so."""
        self.seen.append(json.loads(json.dumps(prompt.__dict__)))
        step = self.steps.pop(0)
        if step.streamed:
            for end in range(1, len(step.text) + 1):
                stream.on_text(step.text[:end])
        return step


def tg5t(model: Script, **more: Any) -> StandInEngine:
    """The stand-in engine with this model in the chat loop itself."""
    engine = build_standin(StandInOptions(**more))
    engine.loop.model = model
    return engine


def test_first_prompt_offers_both_tools() -> None:
    """Atlas's first prompt offers both calc.run and chats.search."""
    model = Script(ModelReply(text="Hello."))
    engine = tg5t(model)
    thread = engine.store.open_thread("atlas", "t")
    _, _, done = engine.loop.submit(TurnRequest(thread, "Hello."))
    done.result(timeout=10)
    prompts = model.seen
    tools = prompts[0]["tools"]
    assert "calc.run" in tools
    assert "chats.search" in tools


def test_calc_run_with_expression() -> None:
    """calc.run with 0.18 * 64.50 puts 11.61 in the next prompt's tool_results."""
    model = Script(
        ModelReply(tool="calc.run", args={"line": "0.18 * 64.50"}),
        ModelReply(text="Done."),
    )
    engine = tg5t(model)
    thread = engine.store.open_thread("atlas", "t")
    _, _, done = engine.loop.submit(TurnRequest(thread, "Calculate."))
    done.result(timeout=10)
    prompts = model.seen
    tool_results = prompts[1]["tool_results"]
    calc_result = [r for r in tool_results if r[0] == "calc.run"]
    assert len(calc_result) == 1
    assert json.loads(calc_result[0][1])["result"] == "11.61"


def test_temporary_chat_no_chats_search() -> None:
    """In a temporary chat chats.search isn't offered and calc.run is."""
    model = Script(ModelReply(text="Hello."))
    engine = tg5t(model)
    thread = engine.store.open_thread("atlas", "t", temporary=True)
    _, _, done = engine.loop.submit(TurnRequest(thread, "Hello."))
    done.result(timeout=10)
    prompts = model.seen
    tools = prompts[0]["tools"]
    assert "chats.search" not in tools
    assert "calc.run" in tools


def test_every_lead_tool_has_words_entry() -> None:
    """Every tool in LEAD_TOOLS has an entry in steps.WORDS."""
    for tool in LEAD_TOOLS:
        assert tool in WORDS, f"{tool} is in LEAD_TOOLS but not in WORDS"
