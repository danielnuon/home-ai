"""Tests for aiplatform.web_lookup.rounds.Rounds.run (wl16-queries)."""

import json
from datetime import date
from typing import Any

from aiplatform.web_lookup.reading import Point
from aiplatform.web_lookup.rounds import Found, Rounds


def _write_search_reply(
    query: str = "oak",
    when: str = "any",
    near_home: bool = False,
) -> str:
    """Return a JSON reply for the write call."""
    obj: dict[str, Any] = {
        "kind": "search",
        "query": query,
        "when": when,
        "near_home": near_home,
    }
    return json.dumps(obj)


def _write_none_reply() -> str:
    """Return a kind-none JSON reply for the write call."""
    return json.dumps({"kind": "none"})


def _write_weather_reply() -> str:
    """Return a kind-weather JSON reply for the write call."""
    return json.dumps({"kind": "weather", "place": "paris", "days": 3})


def _search_reply(sent: str, pages: list[dict[str, str]]) -> dict[str, Any]:
    """Return a search daemon reply."""
    return {"ok": True, "sent": sent, "pages": pages}


def _open_reply(page: dict[str, str]) -> dict[str, Any]:
    """Return an open daemon reply."""
    return {"ok": True, "page": page}


def _reader_reply(
    answer: str,
    points: list[dict[str, Any]],
    steering: bool = False,
    settled: bool = False,
    open_ids: list[int] | None = None,
) -> str:
    """Return a JSON reply for the reader call."""
    obj: dict[str, Any] = {
        "answer": answer,
        "points": points,
        "steering": steering,
        "settled": settled,
        "open": open_ids or [],
    }
    return json.dumps(obj)


class TestSingleSettledSearch:
    """A single settled search makes one call of each kind and returns the exact Found."""

    def test_one_search_settled(self) -> None:
        """One search with a settled reader reply returns Found with citation."""
        write_calls: list[list[dict[str, str]]] = []
        reader_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            return _write_search_reply()

        def reader(msgs: list[dict[str, str]]) -> str:
            reader_calls.append(msgs)
            return _reader_reply(
                answer="oak is a tree",
                points=[{"text": "oak is a deciduous tree", "source": 1}],
                settled=True,
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            return _search_reply(
                "oak",
                [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        result = rounds.run(["owner question"], [], date(2026, 1, 2))

        assert isinstance(result, Found)
        assert result.searched == ("oak",)
        assert result.settled is True
        assert result.urls == ("https://example.com/a",)
        assert result.answers == ("oak is a tree",)
        assert result.points == (Point(text="oak is a deciduous tree", source=1),)
        assert result.urls[result.points[0].source - 1] == "https://example.com/a"
        assert len(call_calls) == 1
        assert call_calls[0] == {
            "op": "search",
            "query": "oak",
            "when": "any",
            "near_home": False,
        }
        assert len(write_calls) == 1
        assert len(reader_calls) == 1


class TestThreeSearchRun:
    """A three-search run with three distinct owner-related queries uses no fourth query."""

    def test_three_searches_no_fourth(self) -> None:
        """Three distinct queries make three searches and stop after the third."""
        write_calls: list[list[dict[str, str]]] = []
        reader_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            idx = len(write_calls)
            if idx == 1:
                return _write_search_reply(query="oak")
            if idx == 2:
                return _write_search_reply(query="acorn")
            return _write_search_reply(query="wood")

        def reader(msgs: list[dict[str, str]]) -> str:
            reader_calls.append(msgs)
            idx = len(reader_calls)
            replies = [
                ("oak is a tree", [{"text": "oak is a deciduous tree", "source": 1}], False, [1]),
                ("oak page", [], False, []),
                ("acorn grows on oak", [{"text": "acorn is an oak nut", "source": 1}], False, [1]),
                ("acorn page", [], False, []),
                (
                    "wood is material from oak",
                    [{"text": "oak wood is strong", "source": 1}],
                    True,
                    [],
                ),
            ]
            ans, pts, stl, oids = replies[idx - 1]
            return _reader_reply(answer=ans, points=pts, settled=stl, open_ids=oids)

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            if req["op"] == "search":
                return _search_reply(
                    req["query"],
                    [
                        {
                            "url": "https://example.com/" + req["query"],
                            "title": req["query"].title(),
                            "text": "Fresh",
                        }
                    ],
                )
            return _open_reply({"url": req["url"], "title": "Page", "text": "Fresh"})

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        result = rounds.run(["owner question"], [], date(2026, 1, 2))

        assert len(call_calls) == 5
        searches = [c for c in call_calls if c["op"] == "search"]
        assert len(searches) == 3
        assert searches[0]["query"] == "oak"
        assert searches[1]["query"] == "acorn"
        assert searches[2]["query"] == "wood"
        assert result.settled is True


class TestWriterPrompts:
    """Later writer prompts contain the earlier queries but never page data."""

    def test_writer_prompts_no_page_data(self) -> None:
        """Writer prompts include tried queries but exclude page content."""
        write_calls: list[list[dict[str, str]]] = []
        reader_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            idx = len(write_calls)
            if idx == 1:
                return _write_search_reply(query="oak")
            return _write_search_reply(query="acorn")

        def reader(msgs: list[dict[str, str]]) -> str:
            reader_calls.append(msgs)
            return _reader_reply(
                answer="oak is a tree",
                points=[{"text": "oak is a deciduous tree", "source": 1}],
                settled=False,
                open_ids=[1],
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            if req["op"] == "search":
                return _search_reply(
                    "oak",
                    [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
                )
            return _open_reply({"url": "https://example.com/a", "title": "Oak", "text": "Fresh"})

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        rounds.run(["owner question"], [], date(2026, 1, 2))

        assert len(write_calls) >= 2
        for i, msgs in enumerate(write_calls):
            user_msg = msgs[1]["content"]
            if i == 0:
                assert "oak" not in user_msg
            else:
                assert "oak" in user_msg
            assert "https://example.com/a" not in user_msg
            assert "Fresh" not in user_msg
            assert "oak is a tree" not in user_msg


class TestDaemonRequests:
    """Daemon requests contain only allowed search fields."""

    def test_search_request_keys(self) -> None:
        """Each search request has exactly the allowed op keys."""
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            return _write_search_reply()

        def reader(msgs: list[dict[str, str]]) -> str:
            return _reader_reply(
                answer="oak is a tree",
                points=[{"text": "oak is a deciduous tree", "source": 1}],
                settled=True,
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            return _search_reply(
                "oak",
                [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        rounds.run(["owner question"], [], date(2026, 1, 2))

        assert len(call_calls) == 1
        search_req = call_calls[0]
        assert set(search_req.keys()) == {"op", "query", "when", "near_home"}
        assert search_req["op"] == "search"


class TestStopAfterOneSearch:
    """Stops after one search when the writer returns nothing."""

    def test_stop_on_same_query_different_case(self) -> None:
        """A repeated query (case-folded) stops the search loop."""
        write_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            if len(write_calls) == 1:
                return _write_search_reply(query="oak")
            return _write_search_reply(query="OAK")

        def reader(msgs: list[dict[str, str]]) -> str:
            return _reader_reply(
                answer="oak is a tree",
                points=[{"text": "oak is a deciduous tree", "source": 1}],
                settled=False,
                open_ids=[1],
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            if req["op"] == "open":
                return _open_reply({"url": req["url"], "title": "Oak", "text": "Fresh"})
            return _search_reply(
                req["query"],
                [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        rounds.run(["owner question"], [], date(2026, 1, 2))

        assert len(write_calls) == 2
        assert len(call_calls) == 2
        searches = [c for c in call_calls if c["op"] == "search"]
        assert len(searches) == 1
        assert [c["op"] for c in call_calls] == ["search", "open"]

    def test_stop_on_kind_none(self) -> None:
        """A kind-None reply from the writer stops the loop."""
        write_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            if len(write_calls) == 1:
                return _write_search_reply(query="oak")
            return _write_none_reply()

        def reader(msgs: list[dict[str, str]]) -> str:
            return _reader_reply(
                answer="oak is a tree",
                points=[{"text": "oak is a deciduous tree", "source": 1}],
                settled=False,
                open_ids=[1],
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            if req["op"] == "open":
                return _open_reply({"url": req["url"], "title": "Oak", "text": "Fresh"})
            return _search_reply(
                req["query"],
                [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        rounds.run(["owner question"], [], date(2026, 1, 2))

        assert len(write_calls) == 2
        assert len(call_calls) == 2
        searches = [c for c in call_calls if c["op"] == "search"]
        assert len(searches) == 1
        assert [c["op"] for c in call_calls] == ["search", "open"]

    def test_stop_on_kind_weather(self) -> None:
        """A kind-weather reply from the writer stops the loop."""
        write_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            if len(write_calls) == 1:
                return _write_search_reply(query="oak")
            return _write_weather_reply()

        def reader(msgs: list[dict[str, str]]) -> str:
            return _reader_reply(
                answer="oak is a tree",
                points=[{"text": "oak is a deciduous tree", "source": 1}],
                settled=False,
                open_ids=[1],
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            if req["op"] == "open":
                return _open_reply({"url": req["url"], "title": "Oak", "text": "Fresh"})
            return _search_reply(
                req["query"],
                [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        rounds.run(["owner question"], [], date(2026, 1, 2))

        assert len(write_calls) == 2
        assert len(call_calls) == 2
        searches = [c for c in call_calls if c["op"] == "search"]
        assert len(searches) == 1
        assert [c["op"] for c in call_calls] == ["search", "open"]

    def test_stop_on_two_malformed_replies(self) -> None:
        """Two malformed replies from the writer stop the loop."""
        write_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            if len(write_calls) == 1:
                return _write_search_reply(query="oak")
            return "not json"

        def reader(msgs: list[dict[str, str]]) -> str:
            return _reader_reply(
                answer="oak is a tree",
                points=[{"text": "oak is a deciduous tree", "source": 1}],
                settled=False,
                open_ids=[1],
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            if req["op"] == "open":
                return _open_reply({"url": req["url"], "title": "Oak", "text": "Fresh"})
            return _search_reply(
                req["query"],
                [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        rounds.run(["owner question"], [], date(2026, 1, 2))

        assert len(write_calls) == 3
        assert len(call_calls) == 2
        searches = [c for c in call_calls if c["op"] == "search"]
        assert len(searches) == 1
        assert [c["op"] for c in call_calls] == ["search", "open"]


class TestPreserveFirstAnswers:
    """The first answer is preserved across multiple searches."""

    def test_first_answer_preserved(self) -> None:
        """The first answer survives when later searches add more."""
        write_calls: list[list[dict[str, str]]] = []
        reader_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            if len(write_calls) == 1:
                return _write_search_reply(query="oak")
            return _write_search_reply(query="acorn")

        def reader(msgs: list[dict[str, str]]) -> str:
            reader_calls.append(msgs)
            if len(reader_calls) == 1:
                return _reader_reply(
                    answer="oak is a tree",
                    points=[{"text": "oak is a deciduous tree", "source": 1}],
                    settled=False,
                )
            return _reader_reply(
                answer="acorn is a nut",
                points=[{"text": "acorn is an oak nut", "source": 1}],
                settled=True,
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            return _search_reply(
                req["query"],
                [
                    {
                        "url": "https://example.com/" + req["query"],
                        "title": req["query"].title(),
                        "text": "Fresh",
                    }
                ],
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        result = rounds.run(["owner question"], [], date(2026, 1, 2))

        assert result.searched == ("oak", "acorn")
        assert result.urls == ("https://example.com/oak", "https://example.com/acorn")
        assert result.answers == ("oak is a tree", "acorn is a nut")
        assert len(reader_calls) == 2
        assert len(write_calls) == 2
        searches = [c for c in call_calls if c["op"] == "search"]
        assert len(searches) == 2


class TestRepeatedSourceUrl:
    """Repeated source URLs are dropped from results."""

    def test_repeated_source_url(self) -> None:
        """The same URL from different searches is kept only once."""
        write_calls: list[list[dict[str, str]]] = []
        reader_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            if len(write_calls) == 1:
                return _write_search_reply(query="oak")
            return _write_search_reply(query="acorn")

        def reader(msgs: list[dict[str, str]]) -> str:
            reader_calls.append(msgs)
            if len(reader_calls) == 1:
                return _reader_reply(
                    answer="oak is a tree",
                    points=[{"text": "oak is a deciduous tree", "source": 1}],
                    settled=False,
                    open_ids=[1],
                )
            return _reader_reply(
                answer="acorn is a nut",
                points=[{"text": "acorn is an oak nut", "source": 1}],
                settled=True,
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            return _search_reply(
                req["query"],
                [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        result = rounds.run(["owner question"], [], date(2026, 1, 2))

        assert len(result.urls) == 1
        assert result.urls == ("https://example.com/a",)
        searches = [c for c in call_calls if c["op"] == "search"]
        assert len(searches) == 2


class TestNoRepeatedReading:
    """No repeated reading of the same page."""

    def test_no_repeated_reading(self) -> None:
        """Each page is read only once across the whole lookup."""
        write_calls: list[list[dict[str, str]]] = []
        reader_calls: list[list[dict[str, str]]] = []
        call_calls: list[dict[str, Any]] = []

        def write(msgs: list[dict[str, str]]) -> str:
            write_calls.append(msgs)
            if len(write_calls) == 1:
                return _write_search_reply(query="oak")
            return _write_search_reply(query="acorn")

        def reader(msgs: list[dict[str, str]]) -> str:
            reader_calls.append(msgs)
            if len(reader_calls) == 1:
                return _reader_reply(
                    answer="oak is a tree",
                    points=[{"text": "oak is a deciduous tree", "source": 1}],
                    settled=False,
                    open_ids=[1],
                )
            return _reader_reply(
                answer="acorn is a nut",
                points=[{"text": "acorn is an oak nut", "source": 1}],
                settled=False,
            )

        def call(req: dict[str, Any]) -> dict[str, Any]:
            call_calls.append(req)
            if req["op"] == "open":
                return _open_reply(
                    {"url": req["url"], "title": "Open Page", "text": "Open text for " + req["url"]}
                )
            return _search_reply(
                req["query"],
                [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=lambda: 0.0)
        rounds.run(["owner question"], [], date(2026, 1, 2))

        assert len(reader_calls) == 2
        assert len(write_calls) == 3
        searches = [c for c in call_calls if c["op"] == "search"]
        opens = [c for c in call_calls if c["op"] == "open"]
        assert len(searches) == 2
        assert len(opens) == 1
        assert [c["op"] for c in call_calls] == ["search", "open", "search"]
