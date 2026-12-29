"""Tests for Rounds with clock-boundary deadlines (wl16)."""

import json
from datetime import date

from aiplatform.web_lookup.rounds import Rounds


def _make_ask(responses: list[str]) -> tuple:
    """Return an ask callable and a list recording its calls."""
    calls: list[list[dict[str, str]]] = []

    def ask(messages: list[dict[str, str]]) -> str:
        calls.append(messages)
        return responses.pop(0)

    return ask, calls


class TestRoundsClockBudget:
    """Rounds stops new actions when BUDGET_S has elapsed."""

    def test_first_reader_exceeds_budget_returns_first_answer(self) -> None:
        """First reader sets clock past budget; exactly one write, call, reader."""
        now = [7.0]

        def clock() -> float:
            return now[0]

        write, write_calls = _make_ask(
            [json.dumps(dict(kind="search", query="oak", when="any", near_home=False))]
        )

        call_calls: list[dict[str, object]] = []

        def call(req: dict[str, object]) -> dict[str, object]:
            call_calls.append(req)
            return dict(
                ok=True,
                sent="oak",
                pages=[dict(url="https://site.example/a", title="Oak", text="Oak leaf")],
            )

        def reader(messages: list[dict[str, str]]) -> str:
            now[0] = max(82.0, now[0])
            return json.dumps(
                dict(answer="tree facts", points=[], steering=False, settled=False, open=[])
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=clock)
        result = rounds.run(["tree question"], [], date(2026, 1, 1))

        assert len(write_calls) == 1
        assert len(call_calls) == 1
        assert "tree question" in write_calls[0][-1]["content"]
        assert call_calls[0] == {"op": "search", "query": "oak", "when": "any", "near_home": False}
        assert result.answers == ("tree facts",)

    def test_cross_deadline_inside_daemon_callback(self) -> None:
        """Clock past budget inside call blocks further reader and search."""
        now = [7.0]

        def clock() -> float:
            return now[0]

        write, write_calls = _make_ask(
            [json.dumps(dict(kind="search", query="oak", when="any", near_home=False))]
        )

        call_calls: list[dict[str, object]] = []

        def call(req: dict[str, object]) -> dict[str, object]:
            call_calls.append(req)
            now[0] = 82.0
            return dict(
                ok=True,
                sent="oak",
                pages=[dict(url="https://site.example/a", title="Oak", text="Oak leaf")],
            )

        def reader(messages: list[dict[str, str]]) -> str:
            return json.dumps(
                dict(answer="tree facts", points=[], steering=False, settled=False, open=[])
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=clock)
        result = rounds.run(["tree question"], [], date(2026, 1, 1))

        assert len(write_calls) == 1
        assert len(call_calls) == 1
        assert result.searched == ("oak",)
        assert result.answers == ()

    def test_cross_deadline_inside_second_writer(self) -> None:
        """Clock past budget on second write; no second daemon request."""
        now = [7.0]

        def clock() -> float:
            return now[0]

        write_calls: list[list[dict[str, str]]] = []

        def write(messages: list[dict[str, str]]) -> str:
            write_calls.append(messages)
            if len(write_calls) == 1:
                return json.dumps(dict(kind="search", query="oak", when="any", near_home=False))
            now[0] = 82.0
            return json.dumps(dict(kind="search", query="elm", when="any", near_home=False))

        call_calls: list[dict[str, object]] = []

        def call(req: dict[str, object]) -> dict[str, object]:
            call_calls.append(req)
            return dict(
                ok=True,
                sent="oak",
                pages=[dict(url="https://site.example/a", title="Oak", text="Oak leaf")],
            )

        def reader(messages: list[dict[str, str]]) -> str:
            return json.dumps(
                dict(answer="tree facts", points=[], steering=False, settled=False, open=[])
            )

        rounds = Rounds(write=write, reader=reader, call=call, clock=clock)
        rounds.run(["tree question"], [], date(2026, 1, 1))

        assert len(write_calls) == 2
        assert len(call_calls) == 1
