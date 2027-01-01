"""The outside mark follows a chat into its branches, its rewritten answers and its parents."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from aiplatform.pipeline_engine.tools import LEAD_TOOLS, OUTSIDE_TOOLS

sys.path.insert(0, str(Path(__file__).resolve().parent))
base: Any = importlib.import_module("test_ad5a_outside_mark")
UID = base.UID


@pytest.fixture
def desk(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """An engine whose two made-up tools record what they are told about outside text."""
    seen: list[tuple[str, str]] = []
    engine = base._engine()

    def handler(name: str) -> Any:
        def run(who: Any, _args: dict[str, Any]) -> dict[str, Any]:
            seen.append((name, who.extra["outside"]))
            return {"note": "made up"}

        return run

    for name in ("web.research", "work.status"):
        engine.tools.handlers[name] = handler(name)
    monkeypatch.setattr(
        "aiplatform.pipeline_engine.tools.LEAD_TOOLS", LEAD_TOOLS | {"web.research"}
    )

    def say(tools: list[str], thread: str | None = None) -> str:
        engine.loop.model = base.ScriptedModel([*tools, None])
        return str(base._chat(engine, "Made-up question", thread))

    return SimpleNamespace(engine=engine, seen=seen, say=say)


def _ask(desk: SimpleNamespace, op: str, thread: str, **more: str) -> str:
    """One Brain request about a chat; returns the chat it ends in."""
    request = {"op": op, "lead": "spark", "thread": thread, **more}
    answer = desk.engine.endpoints.handle(UID, request)
    assert answer["ok"], answer
    base._wait_idle(desk.engine, answer["thread_id"])
    return str(answer["thread_id"])


def _reply(desk: SimpleNamespace, thread: str) -> str:
    """The id of the newest answer on show."""
    turns = base._turns(desk.engine, thread)
    return str([turn["id"] for turn in turns if turn["author"] == "lead"][-1])


def test_a_branch_of_a_branch_keeps_the_mark(desk: SimpleNamespace) -> None:
    """A branch copies the words but not the tool turns, so the mark comes from its parents."""
    first = desk.say(["web.research"])
    second = _ask(desk, "chat.branch", first, turn=_reply(desk, first))
    third = _ask(desk, "chat.branch", second, turn=_reply(desk, second))
    assert len({first, second, third}) == 3
    assert all(t.tool is None for t in desk.engine.store.turns(third) if t.author != "tool")
    desk.say(["work.status"], third)
    assert desk.seen[-1] == ("work.status", "chat")


def test_a_branch_of_a_clean_chat_is_clean(desk: SimpleNamespace) -> None:
    """Having a parent is not a mark by itself."""
    first = desk.say([])
    second = _ask(desk, "chat.branch", first, turn=_reply(desk, first))
    desk.say(["work.status"], second)
    assert desk.seen == [("work.status", "")]


def test_a_rewritten_answer_keeps_the_mark(desk: SimpleNamespace) -> None:
    """The outside answer is off the branch on show, and the chat has still read it."""
    thread = desk.say(["web.research"])
    desk.engine.loop.model = base.ScriptedModel(["work.status", None])
    _ask(desk, "chat.regenerate", thread, turn=_reply(desk, thread))
    assert desk.seen[-1] == ("work.status", "chat")


def test_two_parents_in_a_circle_end(desk: SimpleNamespace) -> None:
    """Chats that name each other as parent are each read once."""
    one, two = desk.say([]), desk.say([])
    store = desk.engine.store
    with store.lock:
        store.conn.execute("UPDATE threads SET parent_thread = ? WHERE id = ?", (two, one))
        store.conn.execute("UPDATE threads SET parent_thread = ? WHERE id = ?", (one, two))
    desk.say(["work.status"], one)
    assert desk.seen == [("work.status", "")]


def test_every_outside_source_is_named() -> None:
    """A chat search counts: an older chat may repeat what a web page said."""
    mail = {"mail.read", "mail.search"}
    names = {"web.lookup", "web.research", "browser.task", "chats.search", "branch.outside"}
    assert mail | names == OUTSIDE_TOOLS
