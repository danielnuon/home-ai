"""Atlas's web tool: what it reads from the chat and what it gives back (task wl9)."""

import json
import sqlite3
from collections.abc import Callable
from datetime import date
from typing import Any

import pytest

from aiplatform.pipeline_engine import lead_web
from aiplatform.pipeline_engine.lead_web import LeadWeb, WebToolError
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.tool_server.identity import Identity
from aiplatform.web_lookup.reading import Point
from aiplatform.web_lookup.rounds import Found, Rounds

DAY = date(2026, 12, 30)


class Chat:
    """One thread; each turn follows the one before it unless told otherwise."""

    def __init__(self, store: WorkStore | None = None) -> None:
        """Open a thread, in a new store or in this one."""
        db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.store = store or WorkStore(db)
        self.thread = self.store.open_thread("atlas", "test")
        self.session = self.store.lead_session(self.thread, "full", "web")
        self.last: str | None = None

    def add(self, author: str, text: str, after: str | None = "last") -> str:
        """Write one turn and return its id."""
        parent = self.last if after == "last" else after
        tool = "notes.read" if author == "tool" else None
        self.last = self.store.add_turn(self.session, parent, author, text, tool=tool).id
        return self.last

    def who(self, turn: str | None = None) -> Identity:
        """Atlas's session for this turn, or the newest."""
        extra = {"thread": self.thread, "turn": turn or self.last}
        return Identity("atlas", "P01", "test", extra=extra)


class FakeRounds:
    """Stands in for the lookup and keeps what it was asked."""

    def __init__(self, found: Found | None = None) -> None:
        """Answer every lookup with ``found``."""
        self.found = found or Found(searched=())
        self.asked: list[tuple[Any, Any, Any]] = []

    def run(self, texts: Any, links: Any, today: Any, _stopped: Any) -> Found:
        """Record one lookup."""
        self.asked.append((texts, links, today))
        return self.found


def tool(chat: Chat, rounds: Any) -> Callable[..., dict[str, Any]]:
    """The handler the tool server calls."""
    return LeadWeb(chat.store, rounds, lambda: DAY).handlers()[lead_web.TOOL]


def test_only_the_owners_words_on_this_branch_are_read() -> None:
    """Not a reply, a note, another branch, a later message, another thread or the arguments."""
    chat, rounds = Chat(), FakeRounds()
    first = chat.add("owner", "tide times in Newport")
    chat.add("lead", "SECRET reply https://example.com/reply")
    chat.add("tool", "SECRET note https://example.com/note")
    question = chat.add("owner", "and tomorrow?")
    chat.add("owner", "SECRET later")
    chat.add("owner", "SECRET other branch", after=first)
    Chat(chat.store).add("owner", "SECRET other thread")
    tool(chat, rounds)(chat.who(question), {"query": "SECRET", "url": "https://example.com/arg"})
    assert rounds.asked == [(("tide times in Newport", "and tomorrow?"), (), DAY)]


def test_the_model_that_writes_the_search_sees_only_those_words() -> None:
    """The same through the real rounds: nothing else of the chat is in its prompt."""
    chat = Chat()
    chat.add("owner", "tide times in Newport")
    chat.add("tool", "SECRET note")
    chat.add("lead", "SECRET reply")
    chat.add("owner", "and tomorrow?")
    prompts: list[Any] = []

    def write(messages: Any) -> str:
        prompts.append(messages)
        return '{"kind": "none"}'

    def never(_: Any) -> Any:
        raise AssertionError

    with pytest.raises(WebToolError, match=lead_web.NOTHING):
        tool(chat, Rounds(write, never, never))(chat.who(), {"query": "SECRET"})
    assert len(prompts) == 1
    assert "and tomorrow?" in json.dumps(prompts)
    assert "SECRET" not in json.dumps(prompts)


@pytest.mark.parametrize("extra", [{}, {"thread": 1, "turn": 1}, {"turn": "T-1"}])
def test_without_a_turn_nothing_is_looked_up(extra: dict[str, Any]) -> None:
    """A session that names no message."""
    chat, rounds = Chat(), FakeRounds()
    chat.add("owner", "tide times")
    with pytest.raises(WebToolError, match=lead_web.NOTHING):
        tool(chat, rounds)(Identity("atlas", "P01", "test", extra=extra), {})
    assert rounds.asked == []


def test_a_turn_of_another_thread_or_of_nobody_is_not_looked_up() -> None:
    """The newest message never stands in for one that isn't there."""
    chat, rounds = Chat(), FakeRounds()
    chat.add("owner", "tide times")
    other = Chat(chat.store).add("owner", "SECRET other thread")
    for turn in (other, "T-none"):
        with pytest.raises(WebToolError, match=lead_web.NOTHING):
            tool(chat, rounds)(chat.who(turn), {})
    lead = chat.add("lead", "hello", after=None)
    with pytest.raises(WebToolError, match=lead_web.NOTHING):
        tool(chat, rounds)(chat.who(lead), {})
    assert rounds.asked == []


@pytest.mark.parametrize(
    ("said", "links"),
    [
        (["https://b.example/2 then (https://a.example/1), https://b.example/2."], "b2 a1"),
        (["https://a.example/1", "https://b.example/2", "what does it say?"], "b2"),
        (["https://a.example/1", "one", "two"], "a1"),
        (["https://a.example/1", "one", "two", "three"], ""),
        (["http://a.example/1 https://localhost/ https://b.example/2"], "b2"),
        (["https://a.example/1", "and http://b.example/2 ?"], ""),
        (["https://a.example/1/2 https://a.example/1"], "a1/2 a1"),
    ],
)
def test_the_links_are_those_of_the_newest_message_with_one(said: list[str], links: str) -> None:
    """In their order, within three messages; a refused link doesn't bring back an older one."""
    chat, rounds = Chat(), FakeRounds()
    for text in said:
        chat.add("owner", text)
        chat.add("lead", "see https://example.com/reply")
    tool(chat, rounds)(chat.who(), {})
    assert rounds.asked[0][1] == tuple(f"https://{k[0]}.example/{k[1:]}" for k in links.split())


def test_what_was_found_is_split_between_atlas_and_the_owner() -> None:
    """The searches and the addresses are in the Owner's part only."""
    chat = Chat()
    chat.add("owner", "tide times")
    found = Found(
        searched=("tide words",),
        urls=("https://example.org/a",),
        answers=("At noon.",),
        points=(Point("High at noon", 1),),
        settled=True,
        ignored=2,
    )
    owner = {"searched": ["tide words"], "urls": ["https://example.org/a"], "ignored": 2}
    assert tool(chat, FakeRounds(found))(chat.who(), {}) == {
        "about": lead_web.ABOUT,
        "settled": True,
        "answers": ["At noon."],
        "points": [{"text": "High at noon", "source": 1}],
        lead_web.FOR_OWNER: owner,
    }


@pytest.mark.parametrize(
    ("found", "part"),
    [
        (
            Found((), forecast={"place": "Newport"}, settled=True),
            {"weather": {"place": "Newport"}},
        ),
        (Found((), unread=True), {"settled": False, "note": lead_web.UNREAD}),
        (Found(()), {"settled": False, "note": lead_web.NO_RESULTS}),
        (Found((), answers=("Yes.",)), {"settled": False, "answers": ["Yes."], "points": []}),
        (
            Found((), points=(Point("a", 1),)),
            {"settled": False, "answers": [], "points": [{"text": "a", "source": 1}]},
        ),
    ],
)
def test_each_kind_of_result_has_its_shape(found: Found, part: dict[str, Any]) -> None:
    """A forecast, results nobody could read, no results, only answers and only points."""
    chat = Chat()
    chat.add("owner", "tide times")
    owner = {"searched": [], "urls": [], "ignored": 0}
    expected = {"about": lead_web.ABOUT, **part, lead_web.FOR_OWNER: owner}
    assert tool(chat, FakeRounds(found))(chat.who(), {}) == expected
