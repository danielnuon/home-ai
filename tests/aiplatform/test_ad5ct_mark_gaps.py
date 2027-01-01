"""The outside mark survives a deleted first chat and a lookup the Owner stopped."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from aiplatform.pipeline_engine.model import ModelReply, StandInModel
from aiplatform.pipeline_engine.tools import BRANCH_MARK, LEAD_TOOLS, OUTSIDE_TOOLS

sys.path.insert(0, str(Path(__file__).resolve().parent))
base: Any = importlib.import_module("test_ad5a_outside_mark")


class Calls(StandInModel):
    """A model that calls the given tools in order and then answers."""

    def __init__(self, *tools: str) -> None:
        """Keep the tools to call."""
        super().__init__()
        self.todo = list(tools)

    def reply(self, prompt: Any, stream: Any = None) -> ModelReply:
        """The next call, or the answer."""
        del prompt, stream
        return ModelReply("", tool=self.todo.pop(0)) if self.todo else ModelReply("Done.")


@pytest.fixture
def desk(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """An engine whose work.status records what it is told; web.research can be stopped."""
    engine = base._engine()
    seen: list[dict[str, str]] = []
    made = SimpleNamespace(engine=engine, seen=seen, stop=False)

    def web(who: Any, _args: dict[str, Any]) -> dict[str, Any]:
        if made.stop:
            engine.loop.halt(who.extra["thread"])
        return {"page": "made-up words"}

    def status(who: Any, _args: dict[str, Any]) -> dict[str, Any]:
        seen.append(dict(who.extra))
        return {}

    engine.tools.handlers["web.research"] = web
    engine.tools.handlers["work.status"] = status
    monkeypatch.setattr(
        "aiplatform.pipeline_engine.tools.LEAD_TOOLS", LEAD_TOOLS | {"web.research"}
    )
    return made


def _say(desk: SimpleNamespace, tools: list[str], thread: str | None = None) -> str:
    """One message whose answer calls ``tools``; returns the chat."""
    desk.engine.loop.model = Calls(*tools)
    return str(base._chat(desk.engine, "Made-up question", thread))


def _branch(desk: SimpleNamespace, thread: str) -> str:
    """Branch a chat at its newest answer."""
    lead = [t for t in desk.engine.store.turns(thread) if t.author == "lead"][-1]
    request = {"op": "chat.branch", "lead": "spark", "thread": thread, "turn": lead.id}
    answer = desk.engine.endpoints.handle(base.UID, request)
    assert answer["ok"], answer
    return str(answer["thread_id"])


def _forget_parent(desk: SimpleNamespace, thread: str) -> None:
    """What deleting the first chat for good does to its branch."""
    with desk.engine.store.lock:
        desk.engine.store.conn.execute(
            "UPDATE threads SET parent_thread = NULL WHERE id = ?", (thread,)
        )


def test_the_mark_outlives_the_first_chat(desk: SimpleNamespace) -> None:
    """A branch of a branch keeps the mark when the chats before it are gone."""
    second = _branch(desk, _say(desk, ["web.research"]))
    _forget_parent(desk, second)
    third = _branch(desk, second)
    _forget_parent(desk, third)
    _say(desk, ["work.status"], third)
    assert desk.seen[-1]["outside"] == "chat"


def test_a_clean_branch_gets_no_mark(desk: SimpleNamespace) -> None:
    """Only a chat that read outside text marks its branch."""
    branch = _branch(desk, _say(desk, []))
    assert all(t.author != "tool" for t in desk.engine.store.turns(branch))


def test_the_mark_is_not_shown(desk: SimpleNamespace) -> None:
    """The Owner sees the same messages and steps in a branch as without the mark."""
    branch = _branch(desk, _say(desk, ["web.research"]))
    turns = base._turns(desk.engine, branch)
    assert [t["author"] for t in turns] == ["owner", "lead"]
    assert BRANCH_MARK not in str(turns)


def test_a_stopped_lookup_leaves_the_mark(desk: SimpleNamespace) -> None:
    """Its searches stand under the stopped answer, so the chat has read outside text."""
    desk.stop = True
    thread = _say(desk, ["web.research"])
    tools = [t for t in desk.engine.store.turns(thread) if t.author == "tool"]
    assert [t.tool for t in tools] == ["web.research"]
    _say(desk, ["work.status"], thread)
    assert desk.seen[-1]["outside"] == "chat"


def test_reply_is_the_answer_being_written(desk: SimpleNamespace) -> None:
    """Not the Owner's message it answers."""
    thread = _say(desk, ["work.status"])
    lead = [t.id for t in desk.engine.store.turns(thread) if t.author == "lead"]
    assert [desk.seen[-1]["reply"]] == lead


def test_no_tool_has_the_name_of_the_mark() -> None:
    """A model can't call it, and it counts as outside text."""
    assert BRANCH_MARK in OUTSIDE_TOOLS
    assert BRANCH_MARK not in LEAD_TOOLS
