"""A tool call stands under the reply from the moment it starts, so Brain can show it running."""

import json
import threading
from collections.abc import Callable
from typing import Any

import pytest

from aiplatform.pipeline_engine.lead_loop import TurnRequest
from aiplatform.pipeline_engine.model import ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.standin import EngineParts, StandInOptions, build_standin
from aiplatform.pipeline_engine.store import Turn

STATUS = "work.status"
COST = "cost.status"


class Script:
    """A model that calls the tools it is given, one a step, then answers."""

    def __init__(self, *calls: str) -> None:
        """The tools to call for the next answer, and what it says after them."""
        self.calls = list(calls)
        self.words = "Fine."
        self.prompts: list[Prompt] = []

    def reply(self, prompt: Prompt, stream: Stream | None = None) -> ModelReply:
        """The next call, or words."""
        _ = stream
        self.prompts.append(prompt)
        return ModelReply(tool=self.calls.pop(0)) if self.calls else ModelReply(self.words)


def start(*calls: str) -> tuple[EngineParts, Script, str]:
    """The engine on the script, with an open thread."""
    model = Script(*calls)
    parts = build_standin(StandInOptions(words=model))
    return parts, model, parts.store.open_thread("atlas", "test")


def handle(parts: EngineParts, tool: str, work: Callable[[], Any]) -> None:
    """Let ``work`` answer the calls to ``tool``."""
    parts.loop.tools.handlers[tool] = lambda _who, _args: work()


def shown(parts: EngineParts, reply_id: str) -> list[tuple[str | None, str, str]]:
    """The tool, state and text of each step of a reply."""
    return [(t.tool, t.state, t.text) for t in parts.store.steps(reply_id)]


def test_a_call_is_one_done_step_under_the_reply() -> None:
    """Nothing hangs under the Owner's message but the reply."""
    parts, model, thread = start(STATUS)
    handle(parts, STATUS, lambda: {"threads": [1, 2]})
    reply = parts.loop.run(TurnRequest(thread, "How is it going?"))
    assert shown(parts, reply.id) == [(STATUS, "done", json.dumps({"threads": [1, 2]}))]
    under_owner = [t for t in parts.store.turns(thread) if t.parent_id == reply.parent_id]
    assert [t.id for t in under_owner] == [reply.id]
    assert model.prompts[1].tool_results == [(STATUS, json.dumps({"threads": [1, 2]}))]
    assert reply.text == "Fine."


def test_the_step_runs_and_brain_is_told_before_and_after_the_call() -> None:
    """The listener sees the reply once with a running step and once with an ended one."""
    parts, _, thread = start(STATUS)
    seen: list[Any] = []

    def listen(turn: Turn) -> None:
        """Keep the reply's words and its steps as they are at this moment."""
        seen.append((turn.author, turn.text, [s[1:] for s in shown(parts, turn.id)]))

    def work() -> dict[str, Any]:
        """Mark the moment of the call."""
        seen.append("call")
        return {}

    parts.loop.listeners.append(listen)
    handle(parts, STATUS, work)
    parts.loop.run(TurnRequest(thread, "How is it going?"))
    before, after = ("lead", "", [("streaming", "")]), ("lead", "", [("done", "{}")])
    assert seen[:3] == [before, "call", after]
    assert seen[3][1] == "Fine."


def test_refused_and_failed_calls_end_as_stopped() -> None:
    """Both steps keep the reason the model got."""
    parts, _, thread = start("made.up", STATUS)

    def fail() -> None:
        """Refuse the arguments."""
        raise ValueError("no such view")

    handle(parts, STATUS, fail)
    reply = parts.loop.run(TurnRequest(thread, "How is it going?"))
    (first, state_1, text_1), (second, state_2, text_2) = shown(parts, reply.id)
    assert (first, state_1, second, state_2) == ("made.up", "stopped", STATUS, "stopped")
    assert "there is no made.up tool here" in text_1
    assert "no such view" in text_2


def test_a_call_that_breaks_the_loop_leaves_no_running_step() -> None:
    """The error goes on as before; the step must not look busy for ever."""
    parts, _, thread = start(STATUS)

    def broken(*_: Any) -> dict[str, Any]:
        """A tool server that can't answer at all."""
        raise RuntimeError("gone")

    parts.loop.tools.call = broken  # type: ignore[method-assign]
    _, reply, done = parts.loop.submit(TurnRequest(thread, "How is it going?"))
    with pytest.raises(RuntimeError, match="gone"):
        done.result(5)
    assert shown(parts, reply.id) == [(STATUS, "stopped", "")]


def test_two_calls_are_two_steps_in_order() -> None:
    """Brain lists them as they were made."""
    parts, _, thread = start(STATUS, COST)
    handle(parts, STATUS, lambda: {"n": 1})
    handle(parts, COST, lambda: {"n": 2})
    reply = parts.loop.run(TurnRequest(thread, "How is it going?"))
    assert shown(parts, reply.id) == [(STATUS, "done", '{"n": 1}'), (COST, "done", '{"n": 2}')]


def test_a_new_answer_has_its_own_steps() -> None:
    """The first answer keeps its own."""
    parts, model, thread = start(STATUS)
    first = parts.loop.run(TurnRequest(thread, "How is it going?"))
    model.calls = [COST]
    again = parts.loop.run(TurnRequest(thread, "", parent_id=first.parent_id, regenerate=True))
    assert [s[0] for s in shown(parts, first.id)] == [STATUS]
    assert [s[0] for s in shown(parts, again.id)] == [COST]


def test_a_call_that_ends_after_stop_keeps_its_result_under_the_stopped_reply() -> None:
    """Under its own reply it can't be taken for the next answer's."""
    parts, model, thread = start(STATUS)
    inside, go_on = threading.Event(), threading.Event()

    def slow() -> dict[str, Any]:
        """Wait until the answer was stopped."""
        inside.set()
        go_on.wait(5)
        return {"n": 1}

    handle(parts, STATUS, slow)
    _, reply, done = parts.loop.submit(TurnRequest(thread, "How is it going?"))
    assert inside.wait(5)
    parts.loop.halt(thread)
    go_on.set()
    done.result(5)
    assert shown(parts, reply.id) == [(STATUS, "done", '{"n": 1}')]
    following = parts.loop.run(TurnRequest(thread, "And now?"))
    assert shown(parts, following.id) == []
    assert model.prompts[-1].recent_turns == [("owner", "How is it going?"), ("owner", "And now?")]


@pytest.mark.parametrize("words", ["", "Half an ans"])
def test_only_a_reply_with_words_is_handed_to_the_model_again(words: str) -> None:
    """An answer stopped before its first word says nothing."""
    parts, model, thread = start()
    reply = parts.loop.run(TurnRequest(thread, "First"))
    parts.store.update_turn(reply.id, words, "stopped")
    parts.loop.run(TurnRequest(thread, "Second"))
    between = [("lead", words)] if words else []
    assert model.prompts[-1].recent_turns == [("owner", "First"), *between, ("owner", "Second")]


def test_a_summary_that_ends_at_an_empty_reply_still_cuts_the_branch() -> None:
    """Else a chat that slept after a stopped answer wakes with its whole past."""
    parts, model, thread = start()
    for number in range(6):
        reply = parts.loop.run(TurnRequest(thread, f"Message {number}"))
    parts.store.update_turn(reply.id, "", "stopped")
    parts.loop.hibernate(parts.store.live_lead_sessions()[0])
    parts.loop.run(TurnRequest(thread, "Awake?"))
    assert model.prompts[-1].recent_turns == [
        ("lead", "Fine."),
        ("owner", "Message 4"),
        ("lead", "Fine."),
        ("owner", "Message 5"),
        ("owner", "Awake?"),
    ]


def test_a_restart_ends_a_step_left_running() -> None:
    """Nothing runs on after the engine stopped."""
    parts, _, thread = start()
    reply = parts.loop.run(TurnRequest(thread, "First"))
    session = parts.store.live_lead_sessions()[0]
    parts.store.add_turn(session, reply.id, "tool", "", tool=STATUS, state="streaming")
    parts.store.recover()
    assert shown(parts, reply.id) == [(STATUS, "stopped", "")]
