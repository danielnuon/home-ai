"""A follow-up question sees what the build report showed for the reply before it."""

import json
from typing import Any

from aiplatform.pipeline_engine.build_view import BuildReport, BuildTask
from aiplatform.pipeline_engine.engine_model import messages_for
from aiplatform.pipeline_engine.lead_loop import FOLLOW_UP_TOOLS, TurnRequest
from aiplatform.pipeline_engine.model import ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.standin import EngineParts, StandInOptions, build_standin

STATUS = "pipeline.status"
REPORT = BuildReport(tasks=(BuildTask("one", "One", "blocked", "ran out of time", "public"),))


class Script:
    """A model that calls the tools it is given, one a step, then answers."""

    def __init__(self) -> None:
        """Nothing asked yet."""
        self.prompts: list[Prompt] = []
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def reply(self, prompt: Prompt, stream: Stream | None = None) -> ModelReply:
        """The next call, or words."""
        _ = stream
        self.prompts.append(prompt)
        if self.calls:
            tool, args = self.calls.pop(0)
            return ModelReply(tool=tool, args=args)
        return ModelReply("Fine.")


def start() -> tuple[EngineParts, Script, str]:
    """The engine on the script, with an open thread."""
    model = Script()
    parts = build_standin(StandInOptions(words=model, build=lambda: REPORT))
    return parts, model, parts.store.open_thread("atlas", "test")


def say(parts: EngineParts, thread: str, text: str) -> str:
    """Ask one question and return the reply's id."""
    return parts.loop.run(TurnRequest(thread, text)).id


def test_a_follow_up_sees_the_last_result_and_the_next_one_does_not() -> None:
    """One reply back only, so an old state of the build doesn't stay in the chat."""
    parts, model, thread = start()
    model.calls = [(STATUS, {"view": "problems"}), (STATUS, {"view": "item", "item": "one"})]
    say(parts, thread, "Anything stuck?")
    assert model.prompts[-1].last_shown == []
    say(parts, thread, "What went wrong with it?")
    shown = model.prompts[-1].last_shown
    assert [(tool, args) for tool, args, _ in shown] == [
        (STATUS, {"view": "problems"}),
        (STATUS, {"view": "item", "item": "one"}),
    ]
    assert all("ran out of time" in result for _, _, result in shown)
    say(parts, thread, "Thanks")
    assert model.prompts[-1].last_shown == []


def test_other_tools_results_are_not_kept() -> None:
    """Text from outside must never reach a turn that didn't ask for it."""
    parts, model, thread = start()
    model.calls = [("work.status", {}), (STATUS, {"view": "problems"}), ("cost.status", {})]
    say(parts, thread, "How is everything?")
    say(parts, thread, "And?")
    assert [tool for tool, _, _ in model.prompts[-1].last_shown] == [STATUS]
    assert {STATUS} == FOLLOW_UP_TOOLS


def test_a_new_answer_to_the_same_question_brings_its_own_results() -> None:
    """Both answers hang under one question; each follow-up sees only its answer's results."""
    parts, model, thread = start()
    model.calls = [(STATUS, {"view": "problems"})]
    first = say(parts, thread, "Anything stuck?")
    asked = parts.store.turn(first)
    assert asked is not None
    model.calls = [(STATUS, {"view": "plan"})]
    again = parts.loop.run(TurnRequest(thread, "", parent_id=asked.parent_id, regenerate=True)).id
    for reply, view in ((first, "problems"), (again, "plan")):
        parts.loop.run(TurnRequest(thread, "More?", parent_id=reply))
        assert [args for _, args, _ in model.prompts[-1].last_shown] == [{"view": view}]


def test_a_refused_call_keeps_its_reason_without_arguments() -> None:
    """The stored result is then a sentence, not the report."""
    parts, model, thread = start()
    model.calls = [(STATUS, {"view": "nope"})]
    say(parts, thread, "Anything stuck?")
    say(parts, thread, "And?")
    ((tool, args, result),) = model.prompts[-1].last_shown
    assert (tool, args) == (STATUS, {})
    assert "unknown view" in json.loads(result)


def test_the_result_stands_before_the_reply_it_led_to() -> None:
    """The order the model saw them in, and it counts toward the prompt's length."""
    turns = [("owner", "a"), ("lead", "b"), ("owner", "c"), ("lead", "d"), ("owner", "e")]
    prompt = Prompt("Atlas", "s", "You are Atlas.", [], recent_turns=turns)
    plain = prompt.tokens()
    prompt.last_shown = [(STATUS, {"view": "plan"}, "x" * 400)]
    messages = messages_for(prompt)
    roles = ["system", "user", "assistant", "user", "assistant", "tool", "assistant", "user"]
    assert [m["role"] for m in messages] == roles
    call = messages[4]["tool_calls"][0]["function"]
    assert call == {"name": STATUS, "arguments": {"view": "plan"}}
    assert (messages[5]["content"], messages[6]["content"]) == ("x" * 400, "d")
    assert prompt.tokens() == plain + 100
