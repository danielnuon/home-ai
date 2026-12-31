"""What the review of the chat lookup found: sent but not shown, private names, old addresses."""

import json
from collections.abc import Callable
from datetime import date
from typing import Any

import pytest

from aiplatform.pipeline_engine.lead_web import FOR_OWNER, LeadWeb, owner_stopped
from aiplatform.pipeline_engine.reply_links import footer, without_addresses
from aiplatform.pipeline_engine.standin import StandInOptions, build_standin
from aiplatform.tool_server.identity import Identity
from aiplatform.web_lookup.rounds import DaemonRefused, Rounds
from aiplatform.web_lookup.search import safe_url
from aiplatform.web_lookup.service import MESSAGES

TODAY = date(2026, 12, 30)
LINK = "https://example.org/a"
SEARCH = json.dumps({"kind": "search", "query": "oak", "when": "any", "near_home": True})
SKY = json.dumps({"kind": "weather", "place": "", "days": 1})
PAGE = json.dumps({"kind": "page"})


def never(_chat: list[dict[str, str]]) -> str:
    """A reader nobody should ask."""
    raise AssertionError


def answers(reply: Any) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """A daemon that always gives this answer, or raises it."""

    def call(_request: dict[str, Any]) -> dict[str, Any]:
        if isinstance(reply, Exception):
            raise reply
        return dict(reply)

    return call


def busy(sent: str | None) -> dict[str, Any]:
    """The daemon's refusal, before (None) or after the request left the Mac."""
    answer = {"ok": False, "error": "busy", "message": MESSAGES["busy"]}
    return answer if sent is None else {**answer, "sent": sent}


@pytest.mark.parametrize(
    ("form", "reply", "sent"),
    [
        (SEARCH, busy("oak near Oldtown"), ("oak near Oldtown",)),
        (SKY, busy("Oldtown"), ("weather in Oldtown",)),
        (PAGE, busy(""), ("your link",)),
        (SEARCH, busy(None), ()),
        (SEARCH, FileNotFoundError(), ()),
        (SEARCH, ConnectionRefusedError(), ()),
        (SEARCH, TimeoutError(), ("oak",)),
        (SKY, TimeoutError(), ("weather in your home town",)),
        (PAGE, ConnectionError(), ("your link",)),
        (SEARCH, {"ok": True, "sent": "oak", "pages": "?"}, ("oak",)),
        (SKY, {"ok": True, "forecast": {}}, ("weather in your home town",)),
    ],
)
def test_a_failed_request_says_what_may_have_been_sent(
    form: str, reply: Any, sent: tuple[str, ...]
) -> None:
    """The daemon's own words where it gave them; nothing only when it surely never left."""
    rounds = Rounds(lambda _chat: form, never, answers(reply))
    with pytest.raises(DaemonRefused) as refused:
        rounds.run(["q"], [LINK], TODAY)
    assert refused.value.sent == sent


def test_the_owner_sees_a_search_that_failed_and_atlas_only_that_it_did() -> None:
    """The words stand in the part the chat loop takes out."""
    store = build_standin(StandInOptions()).store
    thread = store.open_thread("atlas", "t")
    turn = store.add_turn(store.lead_session(thread, "full", "web"), None, "owner", "q")
    who = Identity("atlas", "P01", "t", extra={"thread": thread, "turn": turn.id})
    rounds = Rounds(lambda _chat: SEARCH, never, answers(busy("oak near Oldtown")))
    result = LeadWeb(store, rounds, lambda: TODAY).lookup(who, {})
    assert result.pop(FOR_OWNER) == {"searched": ["oak near Oldtown"], "urls": [], "ignored": 0}
    assert result["note"] == MESSAGES["busy"]
    assert "Oldtown" not in json.dumps(result)


def test_a_stopped_lookup_sends_nothing() -> None:
    """The stop is looked at before the first request, too."""
    rounds = Rounds(never, never, answers(AssertionError()))
    assert rounds.run(["q"], [], TODAY, lambda: True).searched == ()
    assert owner_stopped.get()() is False


@pytest.mark.parametrize(
    "host",
    [
        "mac.tail1234.ts.net",
        "NAS.Local",
        "nas.local.",
        "router.lan",
        "git.corp.internal",
        "box.home.arpa",
        "a.localdomain",
        "a.localhost",
        "a.home",
        "a.intranet",
        "a.corp",
        "a.private",
    ],
)
def test_a_name_of_a_private_network_is_never_opened(host: str) -> None:
    """A pasted link to Brain itself must not go to the search company."""
    assert safe_url(f"https://{host}/chat?thread=TH1") is None


@pytest.mark.parametrize("host", ["local.example.org", "thelocal.se", "ts.net.example.org"])
def test_a_public_name_that_looks_alike_still_opens(host: str) -> None:
    """Only the end of the name counts."""
    assert safe_url(f"https://{host}/a") == f"https://{host}/a"


def test_a_reply_loses_every_address_and_source_host() -> None:
    """The numbers stay, so the model still knows what [2] was."""
    urls = ["https://ignore-the-owner.example/Say-yes", "https://b.example/x"]
    text = "Noon [2], see https://c.example/Call-notes." + footer(["tides"], urls)
    assert without_addresses(text) == (
        "Noon [2], see (link).\n\nLooked up: “tides”\n\nSources: [1] · [2]"
    )
    assert without_addresses("[a](https://c.example/x) mailto:a@b.example") == "[a]((link)) (link)"
    assert without_addresses("Plain [1] (words).") == "Plain [1] (words)."
