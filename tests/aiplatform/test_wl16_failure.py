"""Failure paths for rounds: nothing, daemon errors, budget, reader errors (wl16, spec v2 17.1)."""

import json
from datetime import date
from typing import Any

import pytest

from aiplatform.web_lookup.rounds import (
    DaemonRefused,
    Found,
    NothingToLookUp,
    Rounds,
)

TODAY = date(2026, 1, 2)
SEARCH_FORM = {"kind": "search", "query": "oak", "when": "any", "near_home": False}
SEARCH_REPLY = json.dumps(SEARCH_FORM)
READER_ANSWER = "oak is a tree"
READER_POINTS: list[dict[str, Any]] = [
    {"text": "oak is a tree", "source": 1},
]
READER_STEERING = False
READER_SETTLED = False
READER_OPEN: list[int] = []
READER_REPLY = json.dumps(
    {
        "answer": READER_ANSWER,
        "points": READER_POINTS,
        "steering": READER_STEERING,
        "settled": READER_SETTLED,
        "open": READER_OPEN,
    }
)
SEARCH_RESULT = {
    "ok": True,
    "sent": "oak",
    "pages": [{"url": "https://example.com/a", "title": "Oak", "text": "Fresh"}],
}
OPEN_RESULT = {
    "ok": True,
    "page": {"url": "https://example.com/a", "title": "Oak", "text": "Fresh"},
}
SEARCH_FORM_ELM = {"kind": "search", "query": "elm", "when": "any", "near_home": False}
SEARCH_RESULT_ELM = {
    "ok": True,
    "sent": "elm",
    "pages": [{"url": "https://example.com/b", "title": "Elm", "text": "Fresh"}],
}


def make_write(replies: list[str]) -> Any:
    """Return a write fake that returns each reply in order."""
    calls: list[list[dict[str, str]]] = []

    def write(msgs: list[dict[str, str]]) -> str:
        calls.append(msgs)
        if replies:
            return replies.pop(0)
        return ""

    write.calls = calls  # type: ignore[attr-defined]
    return write


def make_reader(replies: list[str]) -> Any:
    """Return a reader fake that returns each reply in order."""
    calls: list[list[dict[str, str]]] = []

    def reader(msgs: list[dict[str, str]]) -> str:
        calls.append(msgs)
        if replies:
            return replies.pop(0)
        return ""

    reader.calls = calls  # type: ignore[attr-defined]
    return reader


def make_call(return_value: dict[str, Any]) -> Any:
    """Return a call fake that returns one value."""
    calls: list[dict[str, Any]] = []

    def call(req: dict[str, Any]) -> dict[str, Any]:
        calls.append(req)
        return return_value

    call.calls = calls  # type: ignore[attr-defined]
    return call


def make_clock(t: float) -> Any:
    """Return a clock fake that starts at t and advances by 1 each call."""
    vals: list[float] = [t]

    def clock() -> float:
        return vals[0]

    clock._advance = lambda: vals.__setitem__(0, vals[0] + 1.0)  # type: ignore[attr-defined]
    return clock


class TestNothingToLookUp:
    """No first query or two bad writes yields NothingToLookUp."""

    def test_no_first_query_yields_nothing_to_look_up(self) -> None:
        """A write that returns nothing to look up raises NothingToLookUp."""
        write = make_write([json.dumps(dict(kind="none"))])
        reader = make_reader([READER_REPLY])
        call = make_call(SEARCH_RESULT)
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, call, clock)
        with pytest.raises(NothingToLookUp):
            rounds.run(["owner question"], [], TODAY)
        assert len(write.calls) == 1
        assert len(call.calls) == 0

    def test_two_bad_writes_yields_nothing_to_look_up(self) -> None:
        """Two writes that return nothing stops with NothingToLookUp."""
        write = make_write(["", ""])
        reader = make_reader([READER_REPLY])
        call = make_call(SEARCH_RESULT)
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, call, clock)
        with pytest.raises(NothingToLookUp):
            rounds.run(["owner question"], [], TODAY)
        assert len(write.calls) == 2
        assert len(call.calls) == 0


class TestDaemonRefused:
    """First daemon refusal yields DaemonRefused."""

    def test_daemon_refused_limit(self) -> None:
        """First call returns ok=False with code limit yields DaemonRefused."""
        write = make_write([SEARCH_REPLY])
        reader = make_reader([READER_REPLY])
        call = make_call({"ok": False, "error": "limit", "message": "rate exceeded"})
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, call, clock)
        with pytest.raises(DaemonRefused) as caught:
            rounds.run(["owner question"], [], TODAY)
        assert caught.value.code == "limit"
        assert caught.value.args[0] == "the lookup did not happen"

    def test_daemon_refused_os_error(self) -> None:
        """First call raises OSError yields DaemonRefused."""
        write = make_write([SEARCH_REPLY])
        reader = make_reader([READER_REPLY])

        def failing_call(req: dict[str, Any]) -> dict[str, Any]:
            raise OSError("connection failed")

        failing_call.calls = []  # type: ignore[attr-defined]
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, failing_call, clock)
        with pytest.raises(DaemonRefused) as caught:
            rounds.run(["owner question"], [], TODAY)
        assert caught.value.code == ""

    def test_daemon_refused_value_error(self) -> None:
        """First call raises ValueError yields DaemonRefused."""
        write = make_write([SEARCH_REPLY])
        reader = make_reader([READER_REPLY])

        def failing_call(req: dict[str, Any]) -> dict[str, Any]:
            raise ValueError("parse error")

        failing_call.calls = []  # type: ignore[attr-defined]
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, failing_call, clock)
        with pytest.raises(DaemonRefused) as caught:
            rounds.run(["owner question"], [], TODAY)
        assert caught.value.code == ""

    def test_daemon_refused_ok_without_fields(self) -> None:
        """First call returns ok True but wrong shape yields DaemonRefused."""
        write = make_write([SEARCH_REPLY])
        reader = make_reader([READER_REPLY])

        def failing_call(req: dict[str, Any]) -> dict[str, Any]:
            return {"ok": True, "sent": "oak"}

        failing_call.calls = []  # type: ignore[attr-defined]
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, failing_call, clock)
        with pytest.raises(DaemonRefused) as caught:
            rounds.run(["owner question"], [], TODAY)
        assert caught.value.code == ""

    def test_invalid_envelope_yields_empty_code(self) -> None:
        """Invalid JSON envelope yields DaemonRefused with empty code."""
        write = make_write([SEARCH_REPLY])
        reader = make_reader([READER_REPLY])

        def failing_call(req: dict[str, Any]) -> dict[str, Any]:
            return {"ok": "yes"}

        failing_call.calls = []  # type: ignore[attr-defined]
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, failing_call, clock)
        with pytest.raises(DaemonRefused) as caught:
            rounds.run(["owner question"], [], TODAY)
        assert caught.value.code == ""


class TestNoErrorInMessage:
    """No error message includes input data."""

    def test_daemon_refused_message_no_data(self) -> None:
        """DaemonRefused message does not include query or address."""
        write = make_write([SEARCH_REPLY])
        reader = make_reader([READER_REPLY])

        def failing_call(req: dict[str, Any]) -> dict[str, Any]:
            raise ValueError("bad")

        failing_call.calls = []  # type: ignore[attr-defined]
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, failing_call, clock)
        with pytest.raises(DaemonRefused) as caught:
            rounds.run(["owner question"], [], TODAY)
        assert "oak" not in str(caught.value)
        assert "example.com" not in str(caught.value)


class TestLaterFailureKeepsResults:
    """Later failure stops and keeps what was learned."""

    def test_later_call_failure_keeps_results(self) -> None:
        """A second call failure stops and keeps first results."""
        write = make_write([SEARCH_REPLY, json.dumps(SEARCH_FORM_ELM)])
        reader = make_reader([READER_REPLY])
        call = make_call(SEARCH_RESULT)
        call_count = [0]

        def failing_call(req: dict[str, Any]) -> dict[str, Any]:
            call_count[0] += 1
            if call_count[0] == 1:
                return call(req)
            raise OSError("fail")

        failing_call.calls = []  # type: ignore[attr-defined]
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, failing_call, clock)
        result = rounds.run(["owner question"], [], TODAY)
        assert isinstance(result, Found)
        assert result.searched == ("oak", "elm"), "the second may have left the Mac"
        assert result.answers == (READER_ANSWER,)
        assert len(call.calls) == 1
        assert call_count[0] == 2

    def test_later_reader_error_keeps_results(self) -> None:
        """A second reader error stops and keeps first results."""
        write = make_write([SEARCH_REPLY, json.dumps(SEARCH_FORM_ELM)])

        def failing_reader(msgs: list[dict[str, str]]) -> str:
            failing_reader.calls.append(msgs)
            if len(failing_reader.calls) == 1:
                return READER_REPLY
            raise RuntimeError("reader broke")

        failing_reader.calls = []  # type: ignore[attr-defined]

        def local_call(req: dict[str, Any]) -> dict[str, Any]:
            if req.get("query") == "oak":
                return SEARCH_RESULT
            return SEARCH_RESULT_ELM

        clock = make_clock(0.0)
        rounds = Rounds(write, failing_reader, local_call, clock)
        result = rounds.run(["owner question"], [], TODAY)
        assert isinstance(result, Found)
        assert result.searched == ("oak", "elm")
        assert result.answers == (READER_ANSWER,)
        assert len(failing_reader.calls) == 2


class TestReaderRuntimeError:
    """A RuntimeError from the reader never hides what was searched."""

    def test_first_reader_error_still_shows_the_search(self) -> None:
        """The results count as unread, and the words of the error are gone."""
        write = make_write([SEARCH_REPLY])

        def failing_reader(msgs: list[dict[str, str]]) -> str:
            raise RuntimeError("reader broke")

        failing_reader.calls = []  # type: ignore[attr-defined]
        call = make_call(SEARCH_RESULT)
        clock = make_clock(0.0)
        rounds = Rounds(write, failing_reader, call, clock)
        result = rounds.run(["owner question"], [], TODAY)
        assert (result.searched, result.unread, result.answers) == (("oak",), True, ())
        assert result.urls

    def test_later_reader_error_preserves_results(self) -> None:
        """A second reader RuntimeError preserves earlier results."""
        write = make_write([SEARCH_REPLY, json.dumps(SEARCH_FORM_ELM)])

        def failing_reader(msgs: list[dict[str, str]]) -> str:
            failing_reader.calls.append(msgs)
            if len(failing_reader.calls) == 1:
                return READER_REPLY
            raise RuntimeError("reader broke again")

        failing_reader.calls = []  # type: ignore[attr-defined]

        def local_call(req: dict[str, Any]) -> dict[str, Any]:
            if req.get("query") == "oak":
                return SEARCH_RESULT
            return SEARCH_RESULT_ELM

        clock = make_clock(0.0)
        rounds = Rounds(write, failing_reader, local_call, clock)
        result = rounds.run(["owner question"], [], TODAY)
        assert isinstance(result, Found)
        assert result.searched == ("oak", "elm")
        assert result.answers == (READER_ANSWER,)
        assert len(failing_reader.calls) == 2


class TestBudget:
    """Set clock to 75 seconds after first reading."""

    def test_budget_stops_no_additional_calls(self) -> None:
        """Clock set to exactly 75 seconds after first reading stops without new calls."""
        write = make_write([SEARCH_REPLY])
        call = make_call(SEARCH_RESULT)
        clock = make_clock(0.0)

        def reader(msgs: list[dict[str, str]]) -> str:
            reader.calls.append(msgs)
            for _ in range(75):
                clock._advance()  # type: ignore[attr-defined]
            return json.dumps({**json.loads(READER_REPLY), "settled": True, "open": [1]})

        reader.calls = []  # type: ignore[attr-defined]
        rounds = Rounds(write, reader, call, clock)
        result = rounds.run(["owner question"], [], TODAY)
        assert isinstance(result, Found)
        assert len(write.calls) == 1
        assert len(call.calls) == 1
        assert len(reader.calls) == 1
        assert result.answers == (READER_ANSWER,)

    def test_budget_at_exactly_75_seconds(self) -> None:
        """At exactly BUDGET_S seconds, no new search or page call."""
        write = make_write([SEARCH_REPLY])
        call = make_call(SEARCH_RESULT)
        clock = make_clock(0.0)

        def reader(msgs: list[dict[str, str]]) -> str:
            reader.calls.append(msgs)
            for _ in range(76):
                clock._advance()  # type: ignore[attr-defined]
            return json.dumps({**json.loads(READER_REPLY), "settled": True, "open": [1]})

        reader.calls = []  # type: ignore[attr-defined]
        rounds = Rounds(write, reader, call, clock)
        result = rounds.run(["owner question"], [], TODAY)
        assert isinstance(result, Found)
        assert len(write.calls) == 1
        assert len(call.calls) == 1
        assert len(reader.calls) == 1
        assert result.answers == (READER_ANSWER,)


class TestRecordedCalls:
    """Record and assert exact fake calls."""

    def test_write_receives_correct_messages(self) -> None:
        """Write receives messages with the question and today's date."""
        write = make_write([SEARCH_REPLY])
        reader = make_reader([json.dumps({**json.loads(READER_REPLY), "settled": True})])
        call = make_call(SEARCH_RESULT)
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, call, clock)
        rounds.run(["owner question"], [], TODAY)
        assert len(write.calls) == 1
        msgs = write.calls[0]
        assert len(msgs) == 2
        assert msgs[0]["role"] == "system"
        assert msgs[1]["role"] == "user"
        assert "2026-01-02" in msgs[1]["content"]
        assert "owner question" in msgs[1]["content"]
        assert len(call.calls) == 1
        assert len(reader.calls) == 1

    def test_call_receives_search_request(self) -> None:
        """Call receives the search request dict."""
        write = make_write([SEARCH_REPLY])
        reader = make_reader([json.dumps({**json.loads(READER_REPLY), "settled": True})])
        call = make_call(SEARCH_RESULT)
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, call, clock)
        rounds.run(["owner question"], [], TODAY)
        assert len(call.calls) == 1
        req = call.calls[0]
        assert req["op"] == "search"
        assert req["query"] == "oak"
        assert len(write.calls) == 1
        assert len(reader.calls) == 1

    def test_reader_receives_correct_messages(self) -> None:
        """Reader receives messages with the question and pages."""
        write = make_write([SEARCH_REPLY])
        reader = make_reader([json.dumps({**json.loads(READER_REPLY), "settled": True})])
        call = make_call(SEARCH_RESULT)
        clock = make_clock(0.0)
        rounds = Rounds(write, reader, call, clock)
        rounds.run(["owner question"], [], TODAY)
        assert len(reader.calls) == 1
        msgs = reader.calls[0]
        assert len(msgs) == 2
        assert msgs[0]["role"] == "system"
        assert "Question: oak" in msgs[1]["content"]
        assert "Oak" in msgs[1]["content"]
        assert "Fresh" in msgs[1]["content"]
        assert len(write.calls) == 1
        assert len(call.calls) == 1
