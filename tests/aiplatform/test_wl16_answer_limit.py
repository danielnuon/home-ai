"""Tests for Rounds.run with search, open pages, and a second search.

Verifies the last-three-answers limit, the twelve-point cap, source
renumbering, and that opened pages come first in the point list.
"""

import json
from datetime import date
from typing import Any

from aiplatform.web_lookup.rounds import Rounds


def _make_first_search_call() -> dict[str, Any]:
    """Return the daemon response for the first search with two pages."""
    return {
        "ok": True,
        "sent": "oak",
        "pages": [
            {
                "url": "https://site.example/a",
                "title": "Oak",
                "text": "Oak leaf facts about trees",
            },
            {
                "url": "https://site.example/b",
                "title": "Oak Tree",
                "text": "Oak tree details",
            },
        ],
    }


def _make_page1_open_call() -> dict[str, Any]:
    """Return the daemon response for opening page 1."""
    return {
        "ok": True,
        "sent": "",
        "pages": [
            {
                "url": "https://site.example/a",
                "title": "Oak",
                "text": (
                    "Oak leaves are deciduous and can grow up to 6 inches long. "
                    "They have a distinctive lobed shape with 5-7 points on each "
                    "leaf. Oak trees can live for hundreds of years and are known "
                    "for their strength and durability."
                ),
            },
        ],
    }


def _make_page2_open_call() -> dict[str, Any]:
    """Return the daemon response for opening page 2."""
    return {
        "ok": True,
        "sent": "",
        "pages": [
            {
                "url": "https://site.example/b",
                "title": "Oak Tree",
                "text": (
                    "The oak tree is a symbol of strength and endurance. Oak wood "
                    "is used for furniture and barrels. The acorn is the fruit of "
                    "the oak tree. Oak forests cover many temperate regions of the "
                    "world."
                ),
            },
        ],
    }


def _make_second_search_call() -> dict[str, Any]:
    """Return the daemon response for the second search with one page."""
    return {
        "ok": True,
        "sent": "white oak",
        "pages": [
            {
                "url": "https://site.example/c",
                "title": "White Oak",
                "text": (
                    "White oak is a specific type of oak tree with lighter colored "
                    "wood. It is highly valued for construction and barrel making. "
                    "White oak trees have rounded lobes on their leaves."
                ),
            },
        ],
    }


def _first_write_response() -> str:
    """Return the write response for the first search."""
    return json.dumps(dict(kind="search", query="oak", when="any", near_home=False))


def _second_write_response() -> str:
    """Return the write response for the second search."""
    return json.dumps(dict(kind="search", query="white oak", when="any", near_home=False))


def _first_reader_response() -> str:
    """Reader for the first search: no points, not settled, opens both."""
    return json.dumps(
        dict(
            answer="tree facts",
            points=[],
            steering=False,
            settled=False,
            open=[1, 2],
        )
    )


def _page1_reader_response() -> str:
    """Reader after opening page 1: 5 points, not settled."""
    return json.dumps(
        dict(
            answer="oak page 1 facts",
            points=[
                dict(text="Oak leaves can grow up to 6 inches long.", source=1),
                dict(text="Oak leaves have 5-7 lobes on each leaf.", source=1),
                dict(text="Oak trees are deciduous.", source=1),
                dict(text="Oak trees can live for hundreds of years.", source=1),
                dict(text="Oak wood is known for its strength.", source=1),
            ],
            steering=False,
            settled=False,
            open=[],
        )
    )


def _page2_reader_response() -> str:
    """Reader after opening page 2: 5 points, not settled."""
    return json.dumps(
        dict(
            answer="oak page 2 facts",
            points=[
                dict(text="Oak is a symbol of strength and endurance.", source=1),
                dict(text="Oak wood is used for furniture.", source=1),
                dict(text="Oak wood is used for barrels.", source=1),
                dict(text="The acorn is the fruit of the oak tree.", source=1),
                dict(text="Oak forests cover temperate regions.", source=1),
            ],
            steering=False,
            settled=False,
            open=[],
        )
    )


def _second_search_reader_response() -> str:
    """Reader for the second search: settled, 2 points."""
    return json.dumps(
        dict(
            answer="white oak settled answer",
            points=[
                dict(text="White oak has lighter colored wood.", source=1),
                dict(text="White oak has rounded lobes on leaves.", source=1),
            ],
            steering=False,
            settled=True,
            open=[],
        )
    )


def _build_call_fn() -> tuple:
    """Build the call function and its index tracker."""
    call_index = [0]

    def call(request: dict[str, Any]) -> dict[str, Any]:
        call_index[0] += 1
        n = call_index[0]
        if n == 1:
            return _make_first_search_call()
        if n == 2:
            return _make_page1_open_call()
        if n == 3:
            return _make_page2_open_call()
        if n == 4:
            return _make_second_search_call()
        raise AssertionError(f"Unexpected call #{n}: {request}")

    return call, call_index


def _build_write_fn() -> tuple:
    """Build the write function and its call counter."""
    write_calls = [0]

    def write(messages: list[dict[str, str]]) -> str:
        write_calls[0] += 1
        n = write_calls[0]
        if n == 1:
            return _first_write_response()
        return _second_write_response()

    return write, write_calls


def _build_reader_fn() -> tuple:
    """Build the reader function and its call counter."""
    reader_calls = [0]

    def reader(messages: list[dict[str, str]]) -> str:
        reader_calls[0] += 1
        n = reader_calls[0]
        if n == 1:
            return _first_reader_response()
        if n == 2:
            return _page1_reader_response()
        if n == 3:
            return _page2_reader_response()
        if n == 4:
            return _second_search_reader_response()
        raise AssertionError(f"Unexpected reader call #{n}")

    return reader, reader_calls


def _run_rounds() -> Any:
    """Run the Rounds lookup and return the result."""
    call, _ = _build_call_fn()
    write, _ = _build_write_fn()
    reader, _ = _build_reader_fn()

    def clock() -> float:
        return 0.0

    rounds = Rounds(write=write, reader=reader, call=call, clock=clock)
    return rounds.run(["tree question"], [], date(2026, 1, 1))


def _assert_result(result: Any) -> None:
    """Assert all expected properties of the result."""
    # Verify searched: two distinct queries
    assert result.searched == ("oak", "white oak")

    # Verify URLs: all three unique URLs from points
    assert "https://site.example/a" in result.urls
    assert "https://site.example/b" in result.urls
    assert "https://site.example/c" in result.urls

    # All four answers are different: last three answers
    answers = result.answers
    assert len(answers) == 3  # MAX_ANSWERS = 3
    assert answers[0] == "oak page 1 facts"
    assert answers[1] == "oak page 2 facts"
    assert answers[2] == "white oak settled answer"
    assert len(set(answers)) == 3

    # First search had no points from initial reader call.
    # Total 12 points (5+5+2).
    assert len(result.points) == 12

    # Opened points come first: first 10 have sources 1 or 2
    for i in range(10):
        assert result.points[i].source in (1, 2), (
            f"Point {i} source {result.points[i].source} should be 1 or 2"
        )

    # Last 2 from second search have source 3
    assert result.points[10].source == 3
    assert result.points[11].source == 3

    # Check settled
    assert result.settled is True

    # Verify unique second query
    assert result.searched[0] != result.searched[1]


def test_rounds_two_pages_open_two_then_second_search() -> None:
    """One search with two pages opens both, then a second search settles."""
    result = _run_rounds()
    _assert_result(result)
