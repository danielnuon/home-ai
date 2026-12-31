"""Tests for planner_ask: interruption errors become ConflictError."""

from collections.abc import Callable
from typing import Any, cast

import pytest

from aiplatform.inference.arbiter import SwitchRefused
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.router import Deferred, Payload, Request, Router
from aiplatform.inference.worker import (
    ContextTooLong,
    EngineFailed,
    EngineUnavailable,
    NotLoaded,
)
from aiplatform.jobs.idea_ask import ModelStopped
from control_center.backends.errors import ConflictError
from control_center.backends.live_ideas import planner_ask

MESSAGES = [{"role": "system", "content": "abcd"}, {"role": "user", "content": "efghi"}]


class FakeRouter:
    """Sends scripted tokens or raises a configured error from route()."""

    def __init__(
        self,
        *calls: list[tuple[Any, int]],
        stops: tuple[str, ...] = ("finished",),
        raise_on_route: type[Exception] | None = None,
    ) -> None:
        """Keep one list of (token, attempt) for each call or raise on route.

        Args:
            calls: Token scripts for each call, or empty for success.
            stops: Stop reasons to return.
            raise_on_route: If set, route() raises this exception type.
        """
        self.calls = list(calls)
        self.stops = stops
        self.raise_on_route = raise_on_route
        self.seen: list[tuple[Request, Payload]] = []

    def route(self, request: Request, payload: Payload | None = None) -> list[CallRecord]:
        """Stream the next script or raise the configured error."""
        if self.raise_on_route is not None:
            raise self.raise_on_route("synthetic error")
        self.seen.append((request, payload if payload is not None else Payload(messages=())))
        assert payload is not None and payload.on_token is not None
        for token, attempt in self.calls.pop(0):
            payload.on_token(token, attempt)
        return [
            CallRecord(time="t", model="m", family="CONVERSE", role=request.role, stop_reason=stop)
            for stop in self.stops
        ]


def _make_ask(
    raise_on_route: type[Exception] | None = None,
) -> Callable[[list[dict[str, str]]], str]:
    """Build a planner_ask wrapper backed by a FakeRouter.

    Args:
        raise_on_route: Exception type to raise from route(), or None.

    Returns:
        The ask callable from planner_ask.
    """
    fake = FakeRouter(raise_on_route=raise_on_route)
    return planner_ask(cast(Router, fake))


class TestContextTooLong:
    """ContextTooLong becomes ConflictError with the context message."""

    def test_context_too_long_message(self) -> None:
        """ContextTooLong converts to the context-too-long ConflictError."""
        ask = _make_ask(ContextTooLong)
        with pytest.raises(ConflictError) as exc_info:
            ask(MESSAGES)
        assert (
            str(exc_info.value)
            == "This idea chat is too long for the local model. Frame it or start a new one."
        )
        assert isinstance(exc_info.value.__cause__, ContextTooLong)


class TestModelStopped:
    """ModelStopped becomes ConflictError with the finish message."""

    def test_model_stopped_message(self) -> None:
        """ModelStopped converts to the unfinished ConflictError."""
        ask = _make_ask(ModelStopped)
        with pytest.raises(ConflictError) as exc_info:
            ask(MESSAGES)
        assert str(exc_info.value) == "The local model didn't finish. Try again."
        assert isinstance(exc_info.value.__cause__, ModelStopped)


class TestDeferred:
    """Deferred becomes ConflictError with the finish message."""

    def test_deferred_message(self) -> None:
        """Deferred converts to the unfinished ConflictError."""
        ask = _make_ask(Deferred)
        with pytest.raises(ConflictError) as exc_info:
            ask(MESSAGES)
        assert str(exc_info.value) == "The local model didn't finish. Try again."
        assert isinstance(exc_info.value.__cause__, Deferred)


class TestEngineUnavailable:
    """EngineUnavailable becomes ConflictError with the finish message."""

    def test_engine_unavailable_message(self) -> None:
        """EngineUnavailable converts to the unfinished ConflictError."""
        ask = _make_ask(EngineUnavailable)
        with pytest.raises(ConflictError) as exc_info:
            ask(MESSAGES)
        assert str(exc_info.value) == "The local model didn't finish. Try again."
        assert isinstance(exc_info.value.__cause__, EngineUnavailable)


class TestEngineFailed:
    """EngineFailed becomes ConflictError with the finish message."""

    def test_engine_failed_message(self) -> None:
        """EngineFailed converts to the unfinished ConflictError."""
        ask = _make_ask(EngineFailed)
        with pytest.raises(ConflictError) as exc_info:
            ask(MESSAGES)
        assert str(exc_info.value) == "The local model didn't finish. Try again."
        assert isinstance(exc_info.value.__cause__, EngineFailed)


class TestNotLoaded:
    """NotLoaded becomes ConflictError with the finish message."""

    def test_not_loaded_message(self) -> None:
        """NotLoaded converts to the unfinished ConflictError."""
        ask = _make_ask(NotLoaded)
        with pytest.raises(ConflictError) as exc_info:
            ask(MESSAGES)
        assert str(exc_info.value) == "The local model didn't finish. Try again."
        assert isinstance(exc_info.value.__cause__, NotLoaded)


class TestSwitchRefused:
    """SwitchRefused becomes ConflictError with the finish message."""

    def test_switch_refused_message(self) -> None:
        """SwitchRefused converts to the unfinished ConflictError."""
        ask = _make_ask(SwitchRefused)
        with pytest.raises(ConflictError) as exc_info:
            ask(MESSAGES)
        assert str(exc_info.value) == "The local model didn't finish. Try again."
        assert isinstance(exc_info.value.__cause__, SwitchRefused)


class TestSuccess:
    """Success returns the unmodified text."""

    def test_success_returns_text(self) -> None:
        """A successful call returns the joined text unchanged."""
        from aiplatform.inference.engine import Token

        script = [(Token("hello world"), 0)]
        fake = FakeRouter(script)
        ask = planner_ask(cast(Router, fake))
        assert ask(MESSAGES) == "hello world"


class TestValueErrorPassThrough:
    """An ordinary ValueError passes through unchanged."""

    def test_value_error_passes_through(self) -> None:
        """A ValueError from route() is not caught; it propagates."""
        ask = _make_ask(ValueError)
        with pytest.raises(ValueError) as exc_info:
            ask(MESSAGES)
        assert isinstance(exc_info.value, ValueError)
        assert str(exc_info.value) == "synthetic error"
