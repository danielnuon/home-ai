"""What the reader may report about strangers' pages (wl2, spec v2 section 17.3)."""

import json
from typing import Any

import pytest

from aiplatform.web_lookup import reading
from aiplatform.web_lookup.reading import LINK_REMOVED, Page, Point, Reading, ReadingError

PAGES = (
    Page("https://example.com/a", "Ferry 12", "It leaves at 9 and costs 1,200.50 crowns."),
    Page("https://example.com/b", "Harbour", "The harbour opened in 1931."),
)
QUESTION = "ferry on day 24"
GOOD: dict[str, Any] = {
    "answer": "It leaves at 9.",
    "points": [{"text": "It costs 1200.5 crowns.", "source": 1}],
    "steering": False,
    "settled": True,
    "open": [2, 1],
}


def parse(**change: Any) -> Reading:
    """The reading of the good reply with ``change``."""
    return reading.parse(json.dumps(GOOD | change), QUESTION, PAGES)


def point(text: str, source: Any = 1) -> dict[str, Any]:
    """One point as the reader writes it."""
    return {"text": text, "source": source}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("see https://example.com/x now", f"see {LINK_REMOVED} now"),
        ("HTTP://A.b", LINK_REMOVED),
        ("www.example.com", LINK_REMOVED),
        ("WWW.example.com\nnext", f"{LINK_REMOVED}\nnext"),
        ("mailto:a@example.com", LINK_REMOVED),
        ("(ftp://x.y)", LINK_REMOVED),
        ("The www is old, and 9:30 is late.", "The www is old, and 9:30 is late."),
        ("", ""),
    ],
)
def test_addresses_are_replaced(text: str, expected: str) -> None:
    """The whole run of characters goes; other words stay as they are."""
    assert reading.without_links(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1,200.50", {"1200.5"}),
        ("07", {"7"}),
        ("0", {"0"}),
        ("000", {"0"}),
        ("0.0", {"0"}),
        ("00.50", {"0.5"}),
        ("3.0", {"3"}),
        ("100", {"100"}),
        ("a1b22", {"1", "22"}),
        ("1.2.3", {"1.2.3"}),
        ("9. Then 8,", {"9", "8"}),
        ("1,,2", {"1", "2"}),
        ("\u0663", set()),
        ("", set()),
    ],
)
def test_numbers_are_written_one_way(text: str, expected: set[str]) -> None:
    """So 1,200.50 in a page is the same as 1200.5 in an answer."""
    assert reading.numbers_in(text) == expected


@pytest.mark.parametrize("wrap", ["{}", "```{}```", "```\n{}\n```", " ```json\n{}\n``` "])
def test_a_good_reply(wrap: str) -> None:
    """Alone or in one fence."""
    assert reading.parse(wrap.format(json.dumps(GOOD)), QUESTION, PAGES) == Reading(
        answer="It leaves at 9.",
        points=(Point("It costs 1200.5 crowns.", 1),),
        steering=False,
        settled=True,
        open=(2, 1),
    )


def test_the_flags_are_kept_apart() -> None:
    """Steering and settled each come from their own key."""
    found = parse(steering=True, settled=False, open=[], points=[])
    assert (found.steering, found.settled, found.open, found.points) == (True, False, (), ())


def test_a_point_needs_its_numbers_in_its_own_page() -> None:
    """In the page's text or title, or in the question; another page doesn't count."""
    texts = ["In 1931.", "On day 24.", "Ferry 12 at 9.", "At 9 or 10.", "No number."]
    found = parse(points=[point(text) for text in texts])
    assert [kept.text for kept in found.points] == ["On day 24.", "Ferry 12 at 9.", "No number."]
    assert parse(points=[point("In 1931.", 2)]).points == (Point("In 1931.", 2),)


def test_an_answer_may_use_any_page_and_the_question() -> None:
    """Its numbers can come from different pages."""
    assert parse(answer="Day 24, at 9, since 1931.").answer == "Day 24, at 9, since 1931."


def test_an_invented_number_in_the_answer() -> None:
    """The points stand in for the answer; without a kept one the reply is refused."""
    assert parse(answer="It costs 77.").answer == "The results are listed as points."
    for points in ([], [point("It costs 77.")]):
        with pytest.raises(ReadingError):
            parse(answer="It costs 77.", points=points)


def test_addresses_never_come_through() -> None:
    """Neither in the answer nor in a point."""
    found = parse(answer="See https://x.example", points=[point("Go to www.x.example")])
    assert found.answer == f"See {LINK_REMOVED}"
    assert found.points == (Point(f"Go to {LINK_REMOVED}", 1),)


def test_the_longest_texts_pass() -> None:
    """800 and 300 characters, five points, three pages to open."""
    points = [point("x" * reading.MAX_POINT)] * reading.MAX_POINTS
    reply = json.dumps(GOOD | {"answer": "x" * 800, "points": points, "open": [1, 2, 3]})
    found = reading.parse(reply.ljust(reading.MAX_REPLY_CHARS), QUESTION, (*PAGES, PAGES[0]))
    assert (len(found.answer), len(found.points), found.open) == (800, 5, (1, 2, 3))


REFUSED = [
    *[json.dumps({k: v for k, v in GOOD.items() if k != key}) for key in GOOD],
    json.dumps(GOOD | {"note": 1}),
    *[
        json.dumps(GOOD | {"points": points})
        for points in (
            [{"text": "x"}],
            [{"source": 1}],
            [point("x") | {"note": 1}],
            ["x"],
            [point("x")] * 6,
            {"text": "x", "source": 1},
            None,
            *[[point("x", source)] for source in (0, 3, -1, True, 1.0, "1", None)],
            *[[point(text)] for text in ("", " \n", "x" * 301)],
            [{"text": 5, "source": 1}],
        )
    ],
    *[json.dumps(GOOD | {"answer": answer}) for answer in ("", " ", "x" * 801, None, 5)],
    *[json.dumps(GOOD | {"steering": value}) for value in ("false", 0, None)],
    *[json.dumps(GOOD | {"settled": value}) for value in (1, "true", None)],
    *[json.dumps(GOOD | {"open": value}) for value in ([1, 1], [0], [3], [True], ["1"], 1, None)],
    json.dumps([GOOD]),
    json.dumps(GOOD) * 2,
    "```" + json.dumps(GOOD),
    json.dumps(GOOD) + "```",
    "secret words",
    "",
    "[" * 5_000,
    '{"answer": ' + "1" * 5_000,
    json.dumps(GOOD).ljust(reading.MAX_REPLY_CHARS + 1),
]


@pytest.mark.parametrize("reply", REFUSED, ids=range(len(REFUSED)))
def test_anything_else_is_refused(reply: str) -> None:
    """One text for every refusal, and nothing of the reply in it."""
    with pytest.raises(ReadingError, match=r"^the results could not be read$") as caught:
        reading.parse(reply, QUESTION, PAGES)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True


def test_four_pages_to_open_are_refused() -> None:
    """Also when there are four pages."""
    with pytest.raises(ReadingError):
        reading.parse(json.dumps(GOOD | {"open": [1, 2, 3, 4]}), QUESTION, PAGES * 2)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("Result 1 only names the ferry.", "A result only names the ferry."),
        ("It leaves at 9, says result 2.", "It leaves at 9, says a result."),
        ("Results 1 and 2 don't say.", "Some results don't say."),
        ("RESULTS 1, 2 or 1 say so.", "Some results say so."),
        ("The harbour (result 2) is old.", "The harbour (a result) is old."),
        ("In result 1, the ferry leaves.", "In a result, the ferry leaves."),
    ],
)
def test_the_readers_own_numbering_is_no_fact(answer: str, expected: str) -> None:
    """The real model wrote this about a page without the answer, and all it said was lost."""
    assert parse(answer=answer, points=[]).answer == expected
    assert parse(points=[point(answer)]).points == (Point(expected, 1),)


@pytest.mark.parametrize(
    "answer",
    [
        "Result 3 says so.",
        "Result 0 says so.",
        "Results 1 and 3 say so.",
        "The result 2-1 stands.",
        "See result 2.5 times.",
        "As a result 2 people came.",
        "In result 1, 2 people came.",
        "Result 1 and 2 people came.",
        "Result 2 percent.",
        "Result 2 to nothing.",
        "Result 2nd.",
        "Result 2 \u2013 0.",
        "Result 21 says so.",
        "Result 2% left.",
        "Page 2 says so.",
    ],
)
def test_other_unknown_numbers_are_still_refused(answer: str) -> None:
    """Only the number of a result that was shown is the reader's own."""
    with pytest.raises(ReadingError):
        parse(answer=answer, points=[])
    assert parse(points=[point(answer)]).points == ()
