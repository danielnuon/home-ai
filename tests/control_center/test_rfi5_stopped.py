"""Fail before writing a session when the local planner stops.

Contract test of live_ideas(router, vault, data_dir, request) returning SessionIdeas,
where data_dir is tmp_path.  Imports live_ideas from control_center.backends.live_ideas
INSIDE the test so Codex can own the wiring.
"""

from pathlib import Path

import pytest

from aiplatform.inference.arbiter import SwitchRefused
from aiplatform.inference.engine import Token
from aiplatform.inference.router import Payload, Request
from aiplatform.inference.worker import (
    ContextTooLong,
    EngineUnavailable,
)
from control_center.backends.errors import ConflictError

# ---------------------------------------------------------------------------
# Synthetic fakes
# ---------------------------------------------------------------------------


class FakeVault:
    """Records save_idea calls and returns a fixed path."""

    def __init__(self) -> None:
        """Initialise the call recorder."""
        self.saved: list[tuple[str, str]] = []

    def save_idea(self, name: str, text: str) -> str:
        """Record the arguments and return a fixed path."""
        self.saved.append((name, text))
        return "ideas/demo.md"


class FakeRequest:
    """Returns a fixed path for write_request, or raises on refusal."""

    def __init__(self, refuse: bool = False) -> None:
        """Configure whether this instance refuses writes."""
        self.refuse = refuse

    def __call__(self, id: str, text: str) -> str:
        """Return the demo path unless refusal is set."""
        if self.refuse:
            raise ValueError("refused")
        return "requests/demo.md"


class FakeRouter:
    """Sends scripted tokens or raises a configured error from route()."""

    def __init__(
        self,
        *calls: list[tuple[Token, int]],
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

    def route(self, request: Request, payload: Payload | None = None) -> list:
        """Stream the next script or raise the configured error."""
        if self.raise_on_route is not None:
            raise self.raise_on_route("synthetic")
        self.seen.append((request, payload if payload is not None else Payload(messages=())))
        assert payload is not None and payload.on_token is not None
        for token, attempt in self.calls.pop(0):
            payload.on_token(token, attempt)
        return [
            type(
                "CallRecord",
                (),
                {
                    "time": "t",
                    "model": "m",
                    "family": "CONVERSE",
                    "role": request.role,
                    "stop_reason": stop,
                },
            )()
            for stop in self.stops
        ]


# ---------------------------------------------------------------------------
# Test data
# ---------------------------------------------------------------------------

MESSAGES = [
    {"role": "system", "content": "abcd"},
    {"role": "user", "content": "efghi"},
]


# ---------------------------------------------------------------------------
# Parameterised tests: each interruption error raises ConflictError
# ---------------------------------------------------------------------------

INTERRUPTION_ERRORS = [
    (EngineUnavailable, "The local model didn't finish. Try again."),
    (
        ContextTooLong,
        "This idea chat is too long for the local model. Frame it or start a new one.",
    ),
    (SwitchRefused, "The local model didn't finish. Try again."),
]


@pytest.mark.parametrize("error_cls,expected_message", INTERRUPTION_ERRORS)
def test_start_raises_conflict_on_interruption(
    tmp_path: Path, error_cls: type[Exception], expected_message: str
) -> None:
    """Start raises ConflictError with the exact message from planner_ask."""
    # Import live_ideas inside the test so Codex owns the wiring.
    from control_center.backends.live_ideas import live_ideas  # type: ignore[attr-defined]

    fake_router = FakeRouter(raise_on_route=error_cls)
    fake_vault = FakeVault()
    fake_request = FakeRequest()

    ideas = live_ideas(
        router=fake_router,
        vault=fake_vault,
        data_dir=tmp_path,
        request=fake_request,
    )

    with pytest.raises(ConflictError, match=expected_message):
        ideas.start("My idea")

    # No JSON files should exist in tmp_path.
    assert list(tmp_path.rglob("*.json")) == []

    # Neither fake writer should have been called.
    assert fake_vault.saved == []


@pytest.mark.parametrize("error_cls,expected_message", INTERRUPTION_ERRORS)
def test_start_no_json_on_interruption(
    tmp_path: Path, error_cls: type[Exception], expected_message: str
) -> None:
    """tmp_path contains no JSON files after a failed start."""
    from control_center.backends.live_ideas import live_ideas  # type: ignore[attr-defined]

    fake_router = FakeRouter(raise_on_route=error_cls)
    fake_vault = FakeVault()
    fake_request = FakeRequest()

    ideas = live_ideas(
        router=fake_router,
        vault=fake_vault,
        data_dir=tmp_path,
        request=fake_request,
    )

    with pytest.raises(ConflictError, match=expected_message):
        ideas.start("My idea")

    assert list(tmp_path.rglob("*.json")) == []


@pytest.mark.parametrize("error_cls,expected_message", INTERRUPTION_ERRORS)
def test_start_neither_writer_called(
    tmp_path: Path, error_cls: type[Exception], expected_message: str
) -> None:
    """Neither fake writer is called when start fails."""
    from control_center.backends.live_ideas import live_ideas  # type: ignore[attr-defined]

    fake_router = FakeRouter(raise_on_route=error_cls)
    fake_vault = FakeVault()
    fake_request = FakeRequest()

    ideas = live_ideas(
        router=fake_router,
        vault=fake_vault,
        data_dir=tmp_path,
        request=fake_request,
    )

    with pytest.raises(ConflictError, match=expected_message):
        ideas.start("My idea")

    assert fake_vault.saved == []
