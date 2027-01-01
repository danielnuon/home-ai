"""The idea chat's web check (spec v2 section 24): what leaves the Mac, and what stays apart."""

import json
import re
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest

from aiplatform.inference.router import Router
from aiplatform.jobs import idea_check
from aiplatform.jobs.idea_ask import ModelStopped
from aiplatform.jobs.idea_check import (
    QUESTION,
    IdeaCheck,
    from_json,
    to_json,
)
from aiplatform.jobs.idea_sessions import IdeaSession
from aiplatform.web_lookup.rounds import Rounds
from control_center.backends.errors import ConflictError, RefusedError
from control_center.backends.ideas import SessionIdeas
from control_center.backends.live_ideas import CHECKS_FOLDER, live_ideas
from tests.control_center.test_live_ideas import ASK, FRAME, ScriptedRouter

QUERY = json.dumps(
    {"kind": "search", "query": "plant app price", "when": "any", "near_home": False}
)
STRANGER = "Zyxwv reminds you to water plants for 3 dollars"
READING = json.dumps(
    {
        "answer": STRANGER,
        "points": [{"text": STRANGER, "source": 1}],
        "steering": False,
        "settled": True,
        "open": [],
    }
)
PAGE = {"url": "https://www.plants.example/", "title": "Plants", "text": STRANGER}


class Web:
    """The writer, the reader and the daemon, scripted; keeps what each was given."""

    def __init__(self, reply: Any = None, query: str = QUERY) -> None:
        """`reply` is the daemon's answer, or the error it raises."""
        self.reply = reply or {"ok": True, "sent": "plant app price", "pages": [PAGE]}
        self.query = query
        self.asked: list[str] = []
        self.sent: list[dict[str, Any]] = []

    def write(self, messages: list[dict[str, str]]) -> str:
        """Note what the writer saw."""
        self.asked.append(messages[-1]["content"])
        return self.query

    def call(self, request: dict[str, Any]) -> dict[str, Any]:
        """Note the request."""
        self.sent.append(request)
        if isinstance(self.reply, Exception):
            raise self.reply
        return dict(self.reply)

    def rounds(self) -> Rounds:
        """The real steps on these three."""
        return Rounds(self.write, lambda _messages: READING, self.call)


def chat(tmp_path: Path, web: Web | None, *replies: str) -> tuple[SessionIdeas, list[str]]:
    """The real chat on scripted replies, with the notes and requests it wrote."""
    written: list[str] = []

    class Vault:
        def save_idea(self, name: str, text: str) -> str:
            written.append(text)
            return f"drafts/{name}"

    def request(_id: str, text: str) -> str:
        written.append(text)
        return "x"

    router = cast(Router, ScriptedRouter(ASK, FRAME, *replies))
    return live_ideas(router, Vault(), tmp_path, request, web.rounds() if web else None), written


def test_the_web_is_shown_and_never_reaches_the_plan_or_the_request(tmp_path: Path) -> None:
    """A stranger's words are in the check's own file and nowhere else, also after a change."""
    ideas, written = chat(tmp_path, Web(), FRAME, FRAME)
    idea = ideas.start("Tell me which plants need water").id
    ideas.answer(idea, "frame it")
    check = ideas.check(idea).check
    assert check is not None
    assert [(p.text, p.source) for p in check.points] == [(STRANGER, 1)]
    assert [(s.number, s.site) for s in check.sources] == [(1, "plants.example")]
    assert check.searched == ["plant app price"] and not check.earlier_plan
    ideas.revise(idea, "Only the fern")
    ideas.confirm(idea)
    assert len(written) == 3
    assert not any("Zyxwv" in text or "plants.example" in text for text in written)
    assert "Zyxwv" not in (tmp_path / "ideas" / f"{idea}.json").read_text()
    assert "Zyxwv" in (tmp_path / CHECKS_FOLDER / f"{idea}.json").read_text()
    later = ideas.get(idea).check
    assert later is not None and not later.earlier_plan  # the made-up plan came back the same


def test_the_framer_never_sees_a_page(tmp_path: Path) -> None:
    """A change after a check sends the model the conversation, without what was found."""
    seen: list[str] = []

    class Router2(ScriptedRouter):
        def route(self, request: Any, payload: Any) -> list[Any]:
            seen.append(json.dumps(payload.messages))
            return super().route(request, payload)

    class Vault:
        def save_idea(self, name: str, _text: str) -> str:
            return name

    router = cast(Router, Router2(ASK, FRAME, FRAME))
    ideas = live_ideas(router, Vault(), tmp_path, lambda *_: "x", Web().rounds())
    idea = ideas.start("Plants").id
    ideas.answer(idea, "frame it")
    ideas.check(idea)
    ideas.revise(idea, "Only the fern")
    assert ["Zyxwv" in one for one in seen] == [False, False, False]


def test_only_the_idea_as_typed_leaves(tmp_path: Path) -> None:
    """The writer gets the fixed question and the idea: no answer, no plan, no model's words."""
    web = Web()
    ideas, _ = chat(tmp_path, web, FRAME)
    idea = ideas.start("Tell me which plants need water").id
    ideas.frame(idea)
    ideas.revise(idea, "My secret change")
    ideas.check(idea)
    (told,) = web.asked
    assert f"{QUESTION}\n\nTell me which plants need water" in told
    assert "made-up" not in told and "secret" not in told  # the plan and the change
    assert [r["query"] for r in web.sent] == ["plant app price"]


@pytest.mark.parametrize(
    ("web", "error", "words"),
    [
        (None, ConflictError, "switched off"),
        (Web({"ok": False, "error": "off"}), RefusedError, "switched off on this Mac.$"),
        (Web({"ok": False, "error": "busy", "sent": "plant app"}), RefusedError, "for: plant app"),
        (Web(ConnectionRefusedError()), RefusedError, "can't be reached right now.$"),
        (Web(query='{"kind": "none"}'), RefusedError, "into a search"),
    ],
)
def test_a_refusal_says_why_and_what_was_sent(
    tmp_path: Path, web: Web | None, error: type[Exception], words: str
) -> None:
    """Nothing is stored, and the idea stays as it was."""
    ideas, _ = chat(tmp_path, web)
    idea = ideas.start("Plants").id
    ideas.answer(idea, "frame it")
    with pytest.raises(error) as caught:
        ideas.check(idea)
    assert re.search(words, cast(Any, caught.value).reason)
    assert ideas.get(idea).state == "framed" and ideas.get(idea).check is None


def test_only_a_framed_idea_is_checked(tmp_path: Path) -> None:
    """While Spark still asks there is no plan to weigh."""
    web = Web()
    ideas, _ = chat(tmp_path, web)
    with pytest.raises(ConflictError):
        ideas.check(ideas.start("Plants").id)
    assert web.sent == []


def test_a_model_that_stops_before_the_search_is_plain_words(tmp_path: Path) -> None:
    """Nothing left the Mac, and the model's own error isn't shown."""

    def stop(_messages: list[dict[str, str]]) -> str:
        raise ModelStopped("the model stopped: secret")

    web = Web()
    ideas, _ = chat(tmp_path, web)
    ideas._checks = idea_check.IdeaChecks(
        tmp_path / "c", Rounds(stop, stop, web.call), lambda: date(2026, 1, 2)
    )
    idea = ideas.start("Plants").id
    ideas.answer(idea, "frame it")
    with pytest.raises(RefusedError) as caught:
        ideas.check(idea)
    assert caught.value.reason == "Spark couldn't finish the check. Try again."
    assert web.sent == [] and ideas.get(idea).check is None


def test_a_model_that_stops_after_the_search_hides_no_search(tmp_path: Path) -> None:
    """The Owner sees which words left the Mac, also when nothing could be read."""

    def stop(_messages: list[dict[str, str]]) -> str:
        raise ModelStopped("the model stopped: secret")

    web = Web()
    ideas, _ = chat(tmp_path, web)
    ideas._checks = idea_check.IdeaChecks(
        tmp_path / "c", Rounds(web.write, stop, web.call), lambda: date(2026, 1, 2)
    )
    idea = ideas.start("Plants").id
    ideas.answer(idea, "frame it")
    check = ideas.check(idea).check
    assert check is not None and check.searched == ["plant app price"] and check.points == []
    assert check.unread and [s.site for s in check.sources] == ["plants.example"]


def test_a_stored_check_reads_back_and_a_damaged_one_does_not() -> None:
    """Any other shape is refused with a message that quotes nothing."""
    check = IdeaCheck((("p", 1),), ("u",), ("s",), 0, False, "d")
    assert from_json(to_json(check)) == check
    for bad in ("", "[]", "{}", to_json(check).replace('"version": 1', '"version": 2')):
        with pytest.raises(ValueError, match="the stored check can't be read"):
            from_json(bad)


def test_a_search_that_finds_nothing_is_kept_for_this_account_only(tmp_path: Path) -> None:
    """The words that were sent still show."""

    def never(_messages: list[dict[str, str]]) -> str:
        raise AssertionError

    rounds = Rounds(lambda _m: QUERY, never, lambda _r: {"ok": True, "sent": "q", "pages": []})
    checks = idea_check.IdeaChecks(tmp_path, rounds, lambda: date(2026, 1, 2))
    checks.run(IdeaSession("idea-1", "Plants", state="framed", framed="Plan"))
    stored = checks.get("idea-1")
    assert (
        stored is not None
        and stored.searched == ("q",)
        and stored.points == ()
        and not stored.unread
    )
    assert (tmp_path / "idea-1.json").stat().st_mode & 0o077 == 0


def test_a_check_of_an_earlier_plan_says_so(tmp_path: Path) -> None:
    """The plan it was made for has changed since."""
    other = FRAME.replace("A made-up problem", "Another problem")
    ideas, _ = chat(tmp_path, Web(), other)
    idea = ideas.start("Plants").id
    ideas.answer(idea, "frame it")
    ideas.check(idea)
    changed = ideas.revise(idea, "Only the fern").check
    assert changed is not None and changed.earlier_plan


def test_a_search_worded_loosely_by_the_model_is_still_made(tmp_path: Path) -> None:
    """As the local model wrote it on the Mac: one key missing and an age that isn't one."""
    web = Web(query='{"kind": "search", "query": "plant app price", "when": "recent"}')
    ideas, _ = chat(tmp_path, web)
    idea = ideas.start("Plants").id
    ideas.answer(idea, "frame it")
    ideas.check(idea)
    assert web.sent == [
        {"op": "search", "query": "plant app price", "when": "any", "near_home": False}
    ]
    assert (tmp_path / CHECKS_FOLDER).stat().st_mode & 0o077 == 0


def test_the_readers_summary_is_not_kept(tmp_path: Path) -> None:
    """Without a fact it is wrong too often: on the Mac it denied what was in the results."""
    reading = json.dumps(json.loads(READING) | {"points": [], "answer": "Nothing exists."})
    web = Web()
    rounds = Rounds(web.write, lambda _messages: reading, web.call)
    checks = idea_check.IdeaChecks(tmp_path, rounds, lambda: date(2026, 1, 2))
    check = checks.run(IdeaSession("idea-1", "Plants", state="framed", framed="Plan"))
    assert check.points == () and check.urls == (PAGE["url"],)
    assert "Nothing exists" not in to_json(check)
