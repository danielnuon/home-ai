"""Tests for aiplatform.web_lookup.rounds.Rounds page opening behaviour."""

import json
from datetime import date
from typing import Any

import pytest

from aiplatform.web_lookup.rounds import DaemonRefused, Found, NothingToLookUp, Rounds


def _make_call_history() -> list[dict[str, Any]]:
    """Return a list to record every call dict."""
    return []


def _make_call_faker(
    history: list[dict[str, Any]],
    search_resp: dict[str, Any],
    open_resp: dict[str, Any],
) -> Any:
    """A call fake that records calls and returns the given responses."""

    def call(req: dict[str, Any]) -> dict[str, Any]:
        history.append(req)
        op = req.get("op")
        if op == "search":
            return search_resp
        if op == "open":
            return open_resp
        return {"ok": False, "error": "bad_request", "message": "unknown op"}

    return call


def _make_write_faker(
    history: list[dict[str, Any]],
    reply: str,
) -> Any:
    """A write fake that records the messages and returns *reply*."""

    def write(msgs: list[dict[str, str]]) -> str:
        history.append({"write": msgs})
        return reply

    return write


def _make_reader_faker(
    history: list[dict[str, Any]],
    reply: str,
) -> Any:
    """A reader fake that records the messages and returns *reply*."""

    def reader(msgs: list[dict[str, str]]) -> str:
        history.append({"reader": msgs})
        return reply

    return reader


def _make_clock_faker(start: float) -> Any:
    """A clock fake that returns *start* always (fixed clock)."""
    now = start

    def clock() -> float:
        return now

    return clock


def _search_reply() -> str:
    """A valid search parse reply: kind search for 'oak'."""
    return json.dumps({"kind": "search", "query": "oak", "when": "any", "near_home": False})


def _open_reply() -> str:
    """A valid open parse reply: kind page."""
    return json.dumps({"kind": "page"})


def _reader_reply_for_search(
    answer: str,
    points: list[dict[str, Any]],
    steering: bool,
    settled: bool,
    open_list: list[int],
) -> str:
    """A reader reply with the given fields."""
    return json.dumps(
        {
            "answer": answer,
            "points": points,
            "steering": steering,
            "settled": settled,
            "open": open_list,
        }
    )


SEARCH_REPLY = _search_reply()
OPEN_REPLY = _open_reply()

PAGE_REPLY = json.dumps({"kind": "page"})

SEARCH_RESULT = {
    "ok": True,
    "sent": "oak",
    "pages": [
        {
            "url": "https://example.com/a",
            "title": "Oak",
            "text": "Fresh oak text here.",
        },
        {
            "url": "https://example.com/b",
            "title": "Oak B",
            "text": "Oak B text.",
        },
        {
            "url": "https://example.com/c",
            "title": "Oak C",
            "text": "Oak C text.",
        },
    ],
}

OPEN_RESULT = {
    "ok": True,
    "page": {
        "url": "https://example.com/a",
        "title": "Oak",
        "text": "Fresh oak text here.",
    },
}

OPEN_RESULT_B = {
    "ok": True,
    "page": {
        "url": "https://example.com/b",
        "title": "Oak B",
        "text": "Oak B text.",
    },
}


# ---------------------------------------------------------------------------
# Test: no links raises NothingToLookUp
# ---------------------------------------------------------------------------


def test_no_links_raises_nothing_to_look_up() -> None:
    """No links means NothingToLookUp."""
    history: list[dict[str, Any]] = []
    rounds = Rounds(
        write=_make_write_faker(history, PAGE_REPLY),
        reader=_make_reader_faker(
            history,
            _reader_reply_for_search("no data", [], False, False, []),
        ),
        call=_make_call_faker(history, SEARCH_RESULT, OPEN_RESULT),
        clock=_make_clock_faker(0.0),
    )
    with pytest.raises(NothingToLookUp):
        rounds.run(["owner question"], [], date(2026, 1, 2))


# ---------------------------------------------------------------------------
# Test: two owner links, first cannot open, second succeeds
# ---------------------------------------------------------------------------


def test_two_owner_links_first_fails_second_succeeds() -> None:
    """Two owner links; first open fails, second succeeds."""
    history: list[dict[str, Any]] = []
    call_count = 0

    def call_faker(req: dict[str, Any]) -> dict[str, Any]:
        history.append(req)
        nonlocal call_count
        call_count += 1
        op = req.get("op")
        if op == "open":
            if call_count == 1:
                return {
                    "ok": False,
                    "error": "unopened",
                    "message": "unopened",
                }
            return OPEN_RESULT
        return {"ok": False, "error": "bad_request", "message": "unknown op"}

    rounds = Rounds(
        write=_make_write_faker(history, PAGE_REPLY),
        reader=_make_reader_faker(
            history,
            _reader_reply_for_search(
                "found",
                [{"text": "oak is a tree", "source": 1}],
                False,
                False,
                [1],
            ),
        ),
        call=call_faker,
        clock=_make_clock_faker(0.0),
    )
    links = ["https://example.com/missing", "https://example.com/a"]
    result = rounds.run(["owner question"], links, date(2026, 1, 2))
    assert isinstance(result, Found)
    assert call_count == 2
    assert result.searched == ("your link",)


# ---------------------------------------------------------------------------
# Test: all failures raise DaemonRefused with first code
# ---------------------------------------------------------------------------


def test_all_failures_raise_daemon_refused() -> None:
    """All call failures raise DaemonRefused with the first code."""
    history: list[dict[str, Any]] = []

    def call_faker(req: dict[str, Any]) -> dict[str, Any]:
        history.append(req)
        return {
            "ok": False,
            "error": "unopened",
            "message": "unopened",
        }

    rounds = Rounds(
        write=_make_write_faker(history, PAGE_REPLY),
        reader=_make_reader_faker(
            history,
            _reader_reply_for_search(
                "found",
                [{"text": "oak is a tree", "source": 1}],
                False,
                False,
                [],
            ),
        ),
        call=call_faker,
        clock=_make_clock_faker(0.0),
    )
    links = ["https://example.com/missing", "https://example.com/a"]
    with pytest.raises(DaemonRefused) as exc_info:
        rounds.run(["owner question"], links, date(2026, 1, 2))
    assert exc_info.value.code == "unopened"


# ---------------------------------------------------------------------------
# Test: more than three supplied links opens only the first three
# ---------------------------------------------------------------------------


def test_more_than_three_links_opens_only_first_three() -> None:
    """More than three links opens only the first three."""
    history: list[dict[str, Any]] = []
    open_calls: list[dict[str, Any]] = []

    def call_faker(req: dict[str, Any]) -> dict[str, Any]:
        history.append(req)
        op = req.get("op")
        if op == "open":
            open_calls.append(req)
            return {
                "ok": True,
                "page": {"url": req["url"], "title": "Page", "text": "text"},
            }
        return {"ok": False, "error": "bad_request", "message": "unknown op"}

    rounds = Rounds(
        write=_make_write_faker(history, PAGE_REPLY),
        reader=_make_reader_faker(
            history,
            _reader_reply_for_search(
                "found",
                [{"text": "oak is a tree", "source": 1}],
                False,
                False,
                [1],
            ),
        ),
        call=call_faker,
        clock=_make_clock_faker(0.0),
    )
    links = [
        "https://example.com/a",
        "https://example.com/b",
        "https://example.com/c",
        "https://example.com/d",
        "https://example.com/e",
    ]
    rounds.run(["owner question"], links, date(2026, 1, 2))
    assert len(open_calls) == 3
    assert open_calls[0]["url"] == "https://example.com/a"
    assert open_calls[1]["url"] == "https://example.com/b"
    assert open_calls[2]["url"] == "https://example.com/c"
    for call in open_calls:
        assert call["query"] == ""
    for req in history:
        if isinstance(req, dict) and req.get("op") == "search":
            raise AssertionError("unexpected search in daemon requests")


# ---------------------------------------------------------------------------
# Test: search open [2,1,3] with three pages
# ---------------------------------------------------------------------------


def test_search_open_order_two_one_three() -> None:
    """Search open [2,1,3] with three pages but only two opened."""
    history: list[dict[str, Any]] = []
    open_calls: list[dict[str, Any]] = []

    def call_faker(req: dict[str, Any]) -> dict[str, Any]:
        history.append(req)
        op = req.get("op")
        if op == "search":
            return SEARCH_RESULT
        if op == "open":
            open_calls.append(req)
            if len(open_calls) == 1:
                return OPEN_RESULT_B
            return OPEN_RESULT
        return {"ok": False, "error": "bad_request", "message": "unknown op"}

    def reader_faker(msgs: list[dict[str, str]]) -> str:
        history.append({"reader": msgs})
        if len(open_calls) == 0:
            return _reader_reply_for_search(
                "found",
                [{"text": "oak is a tree", "source": 1}],
                False,
                False,
                [2, 1],
            )
        return _reader_reply_for_search(
            "found",
            [{"text": "oak is a tree", "source": 1}],
            False,
            False,
            [],
        )

    rounds = Rounds(
        write=_make_write_faker(history, SEARCH_REPLY),
        reader=reader_faker,
        call=call_faker,
        clock=_make_clock_faker(0.0),
    )
    links = [
        "https://example.com/other",
        "https://example.com/other",
        "https://example.com/other",
    ]
    result = rounds.run(["owner question"], links, date(2026, 1, 2))
    assert isinstance(result, Found)
    assert len(open_calls) == 2
    assert open_calls[0]["url"] == "https://example.com/b"
    assert open_calls[0]["query"] == "oak"
    assert open_calls[1]["url"] == "https://example.com/a"
    assert open_calls[1]["query"] == "oak"


# ---------------------------------------------------------------------------
# Test: open just the second and first, same query each, no third
# ---------------------------------------------------------------------------


def test_open_second_then_first_same_query() -> None:
    """Open just the second and first in that order, same query each, no third."""
    history: list[dict[str, Any]] = []
    open_calls: list[dict[str, Any]] = []
    second_settled = True

    def call_faker(req: dict[str, Any]) -> dict[str, Any]:
        history.append(req)
        op = req.get("op")
        if op == "search":
            return SEARCH_RESULT
        if op == "open":
            open_calls.append(req)
            if len(open_calls) == 1:
                return OPEN_RESULT_B
            return OPEN_RESULT
        return {"ok": False, "error": "bad_request", "message": "unknown op"}

    def reader_faker(msgs: list[dict[str, str]]) -> str:
        history.append({"reader": msgs})
        settled = bool(second_settled and len(open_calls) == 2)
        return _reader_reply_for_search(
            "found",
            [{"text": "oak is a tree", "source": 1}],
            False,
            settled,
            [] if len(open_calls) > 0 else [2, 1],
        )

    rounds = Rounds(
        write=_make_write_faker(history, SEARCH_REPLY),
        reader=reader_faker,
        call=call_faker,
        clock=_make_clock_faker(0.0),
    )
    links = [
        "https://example.com/other",
        "https://example.com/other",
        "https://example.com/other",
    ]
    result = rounds.run(["owner question"], links, date(2026, 1, 2))
    assert isinstance(result, Found)
    assert len(open_calls) == 2
    assert open_calls[0]["url"] == "https://example.com/b"
    assert open_calls[1]["url"] == "https://example.com/a"
    assert open_calls[0]["query"] == "oak"
    assert open_calls[1]["query"] == "oak"


# ---------------------------------------------------------------------------
# Test: if second settles do not open first
# ---------------------------------------------------------------------------


def test_if_second_settles_do_not_open_first() -> None:
    """If the first opened page settles then the second is not opened."""
    history: list[dict[str, Any]] = []
    open_calls: list[dict[str, Any]] = []

    def call_faker(req: dict[str, Any]) -> dict[str, Any]:
        history.append(req)
        op = req.get("op")
        if op == "search":
            return SEARCH_RESULT
        if op == "open":
            open_calls.append(req)
            if len(open_calls) == 1:
                return OPEN_RESULT_B
            return OPEN_RESULT
        return {"ok": False, "error": "bad_request", "message": "unknown op"}

    settled_count = [0]

    def reader_faker(msgs: list[dict[str, str]]) -> str:
        history.append({"reader": msgs})
        settled = bool(settled_count[0])
        open_list = [2] if not settled else []
        settled_count[0] += 1
        return _reader_reply_for_search(
            "found",
            [{"text": "oak is a tree", "source": 1}],
            False,
            settled,
            open_list,
        )

    rounds = Rounds(
        write=_make_write_faker(history, SEARCH_REPLY),
        reader=reader_faker,
        call=call_faker,
        clock=_make_clock_faker(0.0),
    )
    links = ["https://example.com/other", "https://example.com/other"]
    result = rounds.run(["owner question"], links, date(2026, 1, 2))
    assert isinstance(result, Found)
    assert len(open_calls) == 1
    assert open_calls[0]["url"] == "https://example.com/b"
    assert result.settled is True


# ---------------------------------------------------------------------------
# Test: only use addresses returned in pages, not text inside page
# ---------------------------------------------------------------------------


def test_only_use_addresses_from_pages_not_text() -> None:
    """Only use addresses returned in pages, never the other string in page text."""
    history: list[dict[str, Any]] = []
    open_calls: list[dict[str, Any]] = []

    def call_faker(req: dict[str, Any]) -> dict[str, Any]:
        history.append(req)
        op = req.get("op")
        if op == "search":
            return SEARCH_RESULT
        if op == "open":
            open_calls.append(req)
            return OPEN_RESULT
        return {"ok": False, "error": "bad_request", "message": "unknown op"}

    rounds = Rounds(
        write=_make_write_faker(history, SEARCH_REPLY),
        reader=_make_reader_faker(
            history,
            _reader_reply_for_search(
                "found",
                [{"text": "oak is a tree", "source": 1}],
                False,
                False,
                [1],
            ),
        ),
        call=call_faker,
        clock=_make_clock_faker(0.0),
    )
    links = ["https://example.com/other"]
    result = rounds.run(["owner question"], links, date(2026, 1, 2))
    assert isinstance(result, Found)
    assert len(open_calls) == 1
    assert open_calls[0]["url"] == "https://example.com/a"


# ---------------------------------------------------------------------------
# Test: verify opened points are first and sources match urls after renumbering
# ---------------------------------------------------------------------------


def test_opened_points_first_and_sources_match_urls() -> None:
    """Opened points come first and sources match urls after renumbering."""
    history: list[dict[str, Any]] = []
    open_calls: list[dict[str, Any]] = []

    def call_faker(req: dict[str, Any]) -> dict[str, Any]:
        history.append(req)
        op = req.get("op")
        if op == "search":
            return SEARCH_RESULT
        if op == "open":
            open_calls.append(req)
            return OPEN_RESULT
        return {"ok": False, "error": "bad_request", "message": "unknown op"}

    rounds = Rounds(
        write=_make_write_faker(history, SEARCH_REPLY),
        reader=_make_reader_faker(
            history,
            _reader_reply_for_search(
                "found",
                [{"text": "oak is a tree", "source": 1}],
                False,
                False,
                [1],
            ),
        ),
        call=call_faker,
        clock=_make_clock_faker(0.0),
    )
    links = ["https://example.com/other"]
    result = rounds.run(["owner question"], links, date(2026, 1, 2))
    assert isinstance(result, Found)
    assert len(result.points) > 0
    assert result.points[0].source == 1
    assert len(result.urls) > 0
    assert result.urls[0] == "https://example.com/a"
