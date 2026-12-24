"""The idea chat asks the resident model through the router and gets a whole answer or an error."""

from typing import Any, cast

import pytest

from aiplatform.inference.engine import Token
from aiplatform.inference.families import Family
from aiplatform.inference.ledger import CallRecord, Ledger
from aiplatform.inference.router import CloudContext, Deferred, Payload, Request, Router
from aiplatform.inference.worker import Priority
from aiplatform.jobs.idea_ask import ROLE, ModelStopped, router_ask
from aiplatform.pipeline_engine.standin import LEAD_ROLES

MESSAGES = [{"role": "system", "content": "abcd"}, {"role": "user", "content": "efghi"}]


class FakeRouter:
    """Sends scripted tokens and records what it was asked."""

    def __init__(self, *calls: list[tuple[Token, int]], stops: tuple[str, ...] = ("finished",)):
        """Keep one list of (token, attempt) for each call."""
        self.calls = list(calls)
        self.stops = stops
        self.seen: list[tuple[Request, Payload]] = []

    def route(self, request: Request, payload: Payload) -> list[CallRecord]:
        """Stream the next script and return one record for each stop reason."""
        self.seen.append((request, payload))
        assert payload.on_token is not None
        for token, attempt in self.calls.pop(0):
            payload.on_token(token, attempt)
        return [
            CallRecord(time="t", model="m", family="CONVERSE", role=request.role, stop_reason=stop)
            for stop in self.stops
        ]


def ask(router: FakeRouter) -> str:
    """One question to the fake router."""
    return router_ask(cast(Router, router))(MESSAGES)


def test_answer_is_joined_without_thinking() -> None:
    """Tokens are joined and stripped; thinking is left out."""
    script = [(Token("hmm", reasoning=True), 0), (Token(" 1. "), 0), (Token("Who?\n"), 0)]
    assert ask(FakeRouter(script)) == "1. Who?"


def test_a_retry_starts_again() -> None:
    """Only the last attempt's words count, also when it begins with thinking."""
    script = [(Token("bad"), 0), (Token("x", reasoning=True), 1), (Token("good"), 1)]
    assert ask(FakeRouter(script, stops=("loop", "finished"))) == "good"


def test_a_retry_that_only_thinks_is_empty() -> None:
    """The first attempt's words never stand in for an empty second one."""
    script = [(Token("bad"), 0), (Token("x", reasoning=True), 1)]
    with pytest.raises(ModelStopped, match="empty"):
        ask(FakeRouter(script))


def test_request_stays_local_and_interactive() -> None:
    """The role, size, priority and messages arrive; the cloud context is the default one."""
    router = FakeRouter([(Token("ok"), 0)])
    ask(router)
    request, payload = router.seen[0]
    assert request == Request(role="Spark", prompt_tokens=3, priority=Priority.INTERACTIVE)
    assert request.cloud == CloudContext()
    assert payload.messages == tuple(MESSAGES)
    assert payload.tools == ()


def test_another_role() -> None:
    """The caller can name another helper."""
    router = FakeRouter([(Token("ok"), 0)])
    router_ask(cast(Router, router), "Custodian")(MESSAGES)
    assert router.seen[0][0].role == "Custodian"


@pytest.mark.parametrize("stops", [("cancelled",), ("finished", "loop"), ()])
def test_a_cut_answer_is_an_error(stops: tuple[str, ...]) -> None:
    """The last record decides; words that came before a stop are not returned."""
    with pytest.raises(ModelStopped):
        ask(FakeRouter([(Token("half"), 0)], stops=stops))


def test_a_blank_answer_is_an_error() -> None:
    """Blank space is no answer, and the error is not a ValueError."""
    with pytest.raises(ModelStopped):
        ask(FakeRouter([(Token(" \n"), 0)]))
    assert not issubclass(ModelStopped, ValueError)


def test_calls_do_not_mix() -> None:
    """One ``ask`` function keeps nothing between calls."""
    router = FakeRouter([(Token("one"), 0)], [(Token("two"), 0)])
    question = router_ask(cast(Router, router))
    assert [question(MESSAGES), question(MESSAGES)] == ["one", "two"]


def test_router_errors_pass_through() -> None:
    """A deferred call is the caller's to handle."""

    class Busy(FakeRouter):
        """A router whose model isn't loaded."""

        def route(self, request: Request, payload: Payload) -> list[CallRecord]:
            """Refuse the call."""
            raise Deferred("not loaded")

    with pytest.raises(Deferred):
        ask(Busy())


def test_the_engine_knows_the_helpers() -> None:
    """The installed role table answers for every helper on the resident model."""
    router = Router(cast(Any, object()), Ledger(":memory:"), LEAD_ROLES)
    for name in (ROLE, "Custodian", "Wayfinder"):
        assert router.family_of(name) is Family.CONVERSE
