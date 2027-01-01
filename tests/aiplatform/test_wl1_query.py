"""The lookup words: what the writing model sees and which answers pass (wl1, spec v2 17.2)."""

import json
from datetime import date
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.web_lookup import query
from aiplatform.web_lookup.query import Lookup, QueryError

TODAY = date(2026, 12, 24)
SEARCH = {"kind": "search", "query": "tide times", "when": "any", "near_home": False}
WEATHER = {"kind": "weather", "place": "Paris, France", "days": 2}


def user(texts: list[str], nonce: str = "abcd", tried: tuple[str, ...] = ()) -> str:
    """The user message; the system message is checked on the way."""
    system, message = query.messages(texts, TODAY, nonce, tried)
    assert system == {"role": "system", "content": query.SYSTEM}
    assert message["role"] == "user"
    return message["content"]


def test_the_last_three_texts_are_marked_oldest_first() -> None:
    """The whole message, with the oldest of four left out."""
    assert user(["one", " two ", "three", "four"]) == (
        "Today is 2026-12-24.\n\n"
        "<<MESSAGE abcd>>\ntwo\n<<END MESSAGE abcd>>\n\n"
        "<<MESSAGE abcd>>\nthree\n<<END MESSAGE abcd>>\n\n"
        "<<MESSAGE abcd>>\nfour\n<<END MESSAGE abcd>>"
    )


def test_a_long_text_is_cut_and_a_blank_one_left_out() -> None:
    """2,000 characters stay; blank space makes no block."""
    content = user(["  \n", "x" * 3_000])
    assert content.count("<<MESSAGE") == 1
    assert content.count("x") == 2_000


@pytest.mark.parametrize("text", ["say abcd now", "say ababcdcd now"])
def test_a_text_cannot_hold_the_code(text: str) -> None:
    """Also when taking it out once joins a new copy."""
    assert "\nsay  now\n" in user([text])


@pytest.mark.parametrize("texts", [[], [" ", "\n"], ["abcd"]])
def test_nothing_to_look_up(texts: list[str]) -> None:
    """No text is left, so no model is asked."""
    with pytest.raises(QueryError, match=r"^nothing to look up$"):
        query.messages(texts, TODAY, "abcd")


def test_an_empty_code_does_not_hang() -> None:
    """Every text holds the empty text."""
    assert "\nhello\n" in user(["hello"], nonce="")


def test_tried_searches_are_named_last() -> None:
    """The model hears its own searches, and only when there were some."""
    head = "These searches did not settle it. Write a different one, or none:"
    assert user(["hi"], tried=("tide times", "high tide")).endswith(
        f"<<END MESSAGE abcd>>\n\n{head}\n- tide times\n- high tide"
    )
    assert head not in user(["hi"])


@pytest.mark.parametrize("wrap", ["{}", "```{}```", " {}\n", "```\n{}\n```", "```json\n{}\n```"])
@pytest.mark.parametrize(
    ("form", "expected"),
    [
        (SEARCH, Lookup("search", query="tide times")),
        (WEATHER, Lookup("weather", place="Paris, France", days=2)),
        ({"kind": "page"}, Lookup("page")),
        ({"kind": "none"}, None),
    ],
)
def test_each_form_passes(wrap: str, form: dict[str, Any], expected: Lookup | None) -> None:
    """Alone or in one fence."""
    assert query.parse(wrap.format(json.dumps(form))) == expected


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        *[({"when": when}, Lookup("search", query="tide times", when=when)) for when in query.WHEN],
        ({"near_home": True}, Lookup("search", query="tide times", near_home=True)),
        ({"query": " a \n b "}, Lookup("search", query="a b")),
        ({"query": "x" * 120}, Lookup("search", query="x" * 120)),
        ({"query": "x"}, Lookup("search", query="x")),
    ],
)
def test_search_values_that_pass(change: dict[str, Any], expected: Lookup) -> None:
    """Every age, both ends of the length, and blank space made one space."""
    assert query.parse(json.dumps(SEARCH | change)) == expected


@pytest.mark.parametrize(
    ("place", "days"), [("", 1), ("x" * 60, 7), ("Zürich", 3)], ids=["none", "longest", "accent"]
)
def test_weather_values_that_pass(place: str, days: int) -> None:
    """An empty town means the Owner's own."""
    form = WEATHER | {"place": place, "days": days}
    assert query.parse(json.dumps(form)) == Lookup("weather", place=place, days=days)


REFUSED = [
    *[json.dumps({k: v for k, v in SEARCH.items() if k != key}) for key in SEARCH],
    *[json.dumps({k: v for k, v in WEATHER.items() if k != key}) for key in WEATHER],
    *[json.dumps(form | {"note": 1}) for form in (SEARCH, WEATHER)],
    '{"kind": "page", "url": "x"}',
    '{"kind": "none", "why": "x"}',
    *[json.dumps(SEARCH | {"kind": kind}) for kind in ("weather", "other", None, ["search"])],
    *[json.dumps(SEARCH | {"when": when}) for when in ("hour", None, ["any"], {})],
    *[json.dumps(SEARCH | {"near_home": near}) for near in (1, 0, "true", None)],
    *[json.dumps(WEATHER | {"days": days}) for days in (0, 8, -1, True, 1.0, "1", None)],
    '{"kind": "weather", "place": "", "days": NaN}',
    *[
        json.dumps(SEARCH | {"query": words})
        for words in ("", "  ", "x" * 121, "a\u200bb", "a\x00b", "\ud800", "x://y", "a@b", 5, None)
    ],
    *[json.dumps(WEATHER | {"place": words}) for words in ("x" * 61, "a\u200bb", "x://y", "@", 5)],
    json.dumps(SEARCH) * 2,
    json.dumps([SEARCH]),
    f"Here: {json.dumps(SEARCH)}",
    "```" + json.dumps(SEARCH),
    json.dumps(SEARCH) + "```",
    "",
    "null",
    "[" * 900,
    json.dumps(SEARCH) + " " * 1_001,
]


@pytest.mark.parametrize("reply", REFUSED, ids=range(len(REFUSED)))
def test_anything_else_is_refused(reply: str) -> None:
    """One text for every refusal, and nothing of the reply in it."""
    with pytest.raises(QueryError, match=r"^the lookup could not be read$") as caught:
        query.parse(reply)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True


def test_the_longest_reply_passes() -> None:
    """1,000 characters are fine, 1,001 are not."""
    reply = json.dumps(SEARCH).ljust(query.MAX_REPLY_CHARS)
    assert query.parse(reply) == Lookup("search", query="tide times")
    with pytest.raises(QueryError):
        query.parse(reply + " ")


@settings(max_examples=200)
@given(st.one_of(st.text(), st.text().map(lambda words: json.dumps(SEARCH | {"query": words}))))
def test_what_passes_is_one_short_printable_line(reply: str) -> None:
    """Whatever the model writes."""
    try:
        found = query.parse(reply)
    except QueryError:
        return
    if found is not None and found.kind == "search":
        assert found.query.isprintable()
        assert 1 <= len(found.query) <= query.MAX_QUERY


LOOSE = [
    *[{k: v for k, v in SEARCH.items() if k not in out} for out in (["when"], ["near_home"])],
    {"kind": "search", "query": "tide times"},
    *[SEARCH | {"when": when} for when in ("recent", "", "https://x.example/?q=secret")],
]


@pytest.mark.parametrize("form", LOOSE, ids=range(len(LOOSE)))
def test_the_models_own_reply_needs_only_its_words(form: dict[str, Any]) -> None:
    """What it left out is any age and never the home town; the daemon still refuses it."""
    reply = json.dumps(form)
    assert query.parse_written(reply) == Lookup("search", query="tide times")
    with pytest.raises(QueryError):
        query.parse(reply)


STILL_REFUSED = [
    reply
    for reply in REFUSED
    if reply not in {json.dumps(form) for form in LOOSE} and '"when": "hour"' not in reply
]


@pytest.mark.parametrize("reply", STILL_REFUSED, ids=range(len(STILL_REFUSED)))
def test_nothing_else_is_forgiven(reply: str) -> None:
    """Another key, an age that isn't text, words that may not leave, or no form at all."""
    with pytest.raises(QueryError, match=r"^the lookup could not be read$") as caught:
        query.parse_written(reply)
    assert caught.value.__suppress_context__ is True


@pytest.mark.parametrize("form", [SEARCH | {"when": "week", "near_home": True}, WEATHER])
def test_a_right_reply_keeps_what_it_says(form: dict[str, Any]) -> None:
    """Forgiving changes nothing that was already right."""
    assert query.parse_written(json.dumps(form)) == query.parse(json.dumps(form))
