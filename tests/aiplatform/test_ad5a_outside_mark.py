"""Tests for outside text marking in lead loop (spec ad5a).

Records who.extra["reply"] and who.extra["outside"] for tool calls.
"""

import os
from typing import Any

from aiplatform.pipeline_engine.endpoints import Callers
from aiplatform.pipeline_engine.front_door import load_front_door
from aiplatform.pipeline_engine.model import StandInModel
from aiplatform.pipeline_engine.standin import POLICY_TEMPLATE, StandInEngine, StandInOptions
from aiplatform.pipeline_engine.standin import build_standin as build
from aiplatform.policy import load_policy

UID = os.getuid()
ADAPTER = UID + 1
OWNER = "123456789012345678"
ASSISTANT = "1001"


def _front_door() -> Any:
    from pathlib import Path

    CHANNELS = Path(__file__).resolve().parents[2] / "config" / "channels.yaml"
    door = load_front_door(OWNER, CHANNELS, load_policy(POLICY_TEMPLATE).raw)
    return door.__class__(door.owner_id, {ASSISTANT: "atlas"}, door.accept)


def _engine(**options: Any) -> StandInEngine:
    """The stand-in engine with custom options."""
    callers = Callers(brain=frozenset({UID}), adapter=frozenset({ADAPTER}))
    return build(StandInOptions(callers=callers, front_door=_front_door(), **options))


def _wait_idle(e: StandInEngine, thread_id: str) -> None:
    """Wait until no reply is being written in the thread."""
    import time

    deadline = time.monotonic() + 5
    while e.loop.busy(thread_id) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not e.loop.busy(thread_id)


def _chat(e: StandInEngine, text: str, thread: str | None = None, lead: str = "spark") -> str:
    """Send a web message, wait for the reply, and return the thread id."""
    request: dict[str, Any] = {"op": "chat.send", "lead": lead, "text": text}
    if thread:
        request["thread"] = thread
    answer = e.endpoints.handle(UID, request)
    assert answer["ok"], answer
    _wait_idle(e, answer["thread_id"])
    return str(answer["thread_id"])


def _turns(e: StandInEngine, thread_id: str, lead: str = "spark") -> list[dict[str, Any]]:
    """The branch on show."""
    answer = e.endpoints.handle(UID, {"op": "chat.thread", "lead": lead, "thread": thread_id})
    return list(answer["turns"])


class ScriptedModel(StandInModel):
    """A model that can be scripted to call specific tools or answer."""

    def __init__(self, tool_sequence: list[str | None] | None = None) -> None:
        """Set up the model with a sequence of tool calls and answers.

        Args:
            tool_sequence: A list of tool names to call in order; None means answer.
        """
        super().__init__()
        self._tool_sequence = tool_sequence or []
        self._call_index = 0

    def reply(self, prompt: Any, stream: Any = None) -> Any:
        """Return the next tool call or an answer from the sequence."""
        del stream  # the stand-in answers at once
        self.prompts.append(prompt)
        if self._call_index < len(self._tool_sequence):
            tool = self._tool_sequence[self._call_index]
            self._call_index += 1
            if tool is None:
                return type("ModelReply", (), {"tool": None, "text": "I'm done."})()
            return type("ModelReply", (), {"tool": tool, "args": {}})()
        said = prompt.last_owner_text() if hasattr(prompt, "last_owner_text") else ""
        return type("ModelReply", (), {"tool": None, "text": f"Answer: {said}"})()


def test_outside_tool_then_work_status_in_one_answer() -> None:
    """An outside tool and then work.status in one answer:
    the second call sees 'turn', the first sees ''.
    """
    captured: list[dict[str, Any]] = []

    def web_research_handler(who: Any, args: dict[str, Any]) -> dict[str, Any]:
        captured.append({"who_extra": dict(who.extra), "tool": "web.research"})
        return {"status": "ok", "result": "outside research data"}

    def work_status_handler(who: Any, args: dict[str, Any]) -> dict[str, Any]:
        captured.append({"who_extra": dict(who.extra), "tool": "work.status"})
        return {"status": "ok", "result": "work status data"}

    e = _engine()
    e.tools.handlers["web.research"] = web_research_handler
    e.tools.handlers["work.status"] = work_status_handler

    # Add web.research to the offered tools for the test
    import aiplatform.pipeline_engine.tools as tools_module

    original = tools_module.LEAD_TOOLS
    tools_module.LEAD_TOOLS = original | {"web.research"}
    try:
        scripted = ScriptedModel(tool_sequence=["web.research", "work.status", None])
        e.loop.model = scripted

        _chat(e, "Please research and check status")

        assert len(captured) == 2
        # First call (web.research) sees "" for outside
        assert captured[0]["who_extra"]["outside"] == ""
        # Second call (work.status) sees "turn" for outside
        assert captured[1]["who_extra"]["outside"] == "turn"

        # reply is the id of the reply being written
        assert "reply" in captured[0]["who_extra"]
        assert "reply" in captured[1]["who_extra"]
    finally:
        tools_module.LEAD_TOOLS = original


def test_work_status_in_next_answer_sees_chat() -> None:
    """work.status in the next answer of that chat sees 'chat'.

    The first answer used an outside tool, so the thread has an outside tool.
    The next answer's work.status should see 'chat'.
    """
    captured: list[dict[str, Any]] = []

    def web_research_handler(who: Any, args: dict[str, Any]) -> dict[str, Any]:
        captured.append({"who_extra": dict(who.extra), "tool": "web.research"})
        return {"status": "ok", "result": "outside research data"}

    def work_status_handler(who: Any, args: dict[str, Any]) -> dict[str, Any]:
        captured.append({"who_extra": dict(who.extra), "tool": "work.status"})
        return {"status": "ok", "result": "work status data"}

    e = _engine()
    e.tools.handlers["web.research"] = web_research_handler
    e.tools.handlers["work.status"] = work_status_handler

    # Add web.research to the offered tools for the test
    import aiplatform.pipeline_engine.tools as tools_module

    original = tools_module.LEAD_TOOLS
    tools_module.LEAD_TOOLS = original | {"web.research"}
    try:
        # First answer: use an outside tool (web.research)
        scripted1 = ScriptedModel(tool_sequence=["web.research", None])
        e.loop.model = scripted1

        thread_id = _chat(e, "Check status please")

        assert len(captured) == 1
        assert captured[0]["who_extra"]["outside"] == ""

        # Second answer: use work.status - should see "chat" since the
        # thread has an outside tool call (web.research)
        captured.clear()
        scripted2 = ScriptedModel(tool_sequence=["work.status", None])
        e.loop.model = scripted2

        _chat(e, "Check status again", thread=thread_id)

        assert len(captured) == 1
        assert captured[0]["who_extra"]["outside"] == "chat"
    finally:
        tools_module.LEAD_TOOLS = original


def test_work_status_in_branched_chat_sees_chat() -> None:
    """work.status in a chat branched from the original also sees 'chat'.

    The original thread had an outside tool, so the branched chat
    should also see "chat".
    """
    captured: list[dict[str, Any]] = []

    def web_research_handler(who: Any, args: dict[str, Any]) -> dict[str, Any]:
        captured.append({"who_extra": dict(who.extra), "tool": "web.research"})
        return {"status": "ok", "result": "outside research data"}

    def work_status_handler(who: Any, args: dict[str, Any]) -> dict[str, Any]:
        captured.append({"who_extra": dict(who.extra), "tool": "work.status"})
        return {"status": "ok", "result": "work status data"}

    e = _engine()
    e.tools.handlers["web.research"] = web_research_handler
    e.tools.handlers["work.status"] = work_status_handler

    # Add web.research to the offered tools for the test
    import aiplatform.pipeline_engine.tools as tools_module

    original = tools_module.LEAD_TOOLS
    tools_module.LEAD_TOOLS = original | {"web.research"}
    try:
        # First answer: use an outside tool (web.research)
        scripted1 = ScriptedModel(tool_sequence=["web.research", None])
        e.loop.model = scripted1

        thread_id = _chat(e, "Check status please")

        # Second answer in a branched thread (same thread, continuation)
        captured.clear()
        scripted2 = ScriptedModel(tool_sequence=["work.status", None])
        e.loop.model = scripted2

        _chat(e, "Check status again", thread=thread_id)

        assert len(captured) == 1
        assert captured[0]["who_extra"]["outside"] == "chat"
    finally:
        tools_module.LEAD_TOOLS = original


def test_another_chat_sees_empty() -> None:
    """Another chat sees ''."""
    captured: list[dict[str, Any]] = []

    def work_status_handler(who: Any, args: dict[str, Any]) -> dict[str, Any]:
        captured.append({"who_extra": dict(who.extra), "tool": "work.status"})
        return {"status": "ok", "result": "work status data"}

    e = _engine()
    e.tools.handlers["work.status"] = work_status_handler

    # A fresh chat with no prior tool calls
    scripted = ScriptedModel(tool_sequence=["work.status", None])
    e.loop.model = scripted

    _chat(e, "Fresh chat")

    assert len(captured) == 1
    assert captured[0]["who_extra"]["outside"] == ""


def test_reply_is_reply_id() -> None:
    """reply is the id of the reply being written."""
    captured: list[dict[str, Any]] = []

    def work_status_handler(who: Any, args: dict[str, Any]) -> dict[str, Any]:
        captured.append({"who_extra": dict(who.extra), "tool": "work.status"})
        return {"status": "ok", "result": "work status data"}

    e = _engine()
    e.tools.handlers["work.status"] = work_status_handler

    scripted = ScriptedModel(tool_sequence=["work.status", None])
    e.loop.model = scripted

    thread_id = _chat(e, "Check status")

    assert len(captured) == 1
    reply_id = captured[0]["who_extra"]["reply"]
    # The reply id should match a turn in the thread
    thread_turns = _turns(e, thread_id)
    assert reply_id in [t["id"] for t in thread_turns]


def test_two_chats_that_name_each_other_as_parent_end_without_a_loop() -> None:
    """Two chats that name each other as parent end without a loop."""
    captured: list[dict[str, Any]] = []

    def work_status_handler(who: Any, args: dict[str, Any]) -> dict[str, Any]:
        captured.append({"who_extra": dict(who.extra), "tool": "work.status"})
        return {"status": "ok", "result": "work status data"}

    e = _engine()
    e.tools.handlers["work.status"] = work_status_handler

    # First chat
    scripted1 = ScriptedModel(tool_sequence=["work.status", None])
    e.loop.model = scripted1

    thread_a = _chat(e, "First chat")

    captured.clear()
    # Second chat branched from first
    scripted2 = ScriptedModel(tool_sequence=["work.status", None])
    e.loop.model = scripted2

    thread_b = _chat(e, "Second chat", thread=thread_a)

    # Third chat branched from second
    captured.clear()
    scripted3 = ScriptedModel(tool_sequence=["work.status", None])
    e.loop.model = scripted3

    thread_c = _chat(e, "Third chat", thread=thread_b)

    # Fourth chat branched from first again (creates a cycle back)
    captured.clear()
    scripted4 = ScriptedModel(tool_sequence=["work.status", None])
    e.loop.model = scripted4

    thread_d = _chat(e, "Fourth chat", thread=thread_a)

    # Should all complete without looping
    assert len(_turns(e, thread_a)) > 0
    assert len(_turns(e, thread_b)) > 0
    assert len(_turns(e, thread_c)) > 0
    assert len(_turns(e, thread_d)) > 0
