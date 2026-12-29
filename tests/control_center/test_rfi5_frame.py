"""Live-ideas wiring: frame a private idea and confirm it.

Tests the live_ideas(router, vault, data_dir, request) path that produces
a SessionIdeas with no real network, live services or model execution.
"""

from pathlib import Path

import pytest

from aiplatform.inference.engine import Token
from aiplatform.inference.router import Payload, Request
from control_center.backends.errors import ConflictError

FRAME_REPLY = (
    "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\nRECOMMENDATION: Try it.\n"
)


class FakeRouter:
    """Sends scripted tokens and records what it was asked."""

    def __init__(self, *calls: list[tuple[str, int]], stops: tuple[str, ...] = ("finished",)):
        """Keep one list of (token_text, attempt) for each call."""
        self.calls = list(calls)
        self.stops = stops
        self.seen: list[tuple[Request, Payload]] = []

    def route(self, request: Request, payload: Payload) -> list:
        """Stream the next script and return one record for each stop reason."""
        self.seen.append((request, payload))
        assert payload.on_token is not None
        for token_text, attempt in self.calls.pop(0):
            payload.on_token(Token(token_text), attempt)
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


class FakeVault:
    """Records save_idea calls and returns a fixed path."""

    def __init__(self) -> None:
        """Set up an empty call log."""
        self.saved: list[tuple[str, str]] = []

    def save_idea(self, name: str, text: str) -> str:
        """Record the call and return a synthetic path."""
        self.saved.append((name, text))
        return "ideas/demo.md"


class FakeRequest:
    """Records request calls and returns a fixed path."""

    def __init__(self) -> None:
        """Set up an empty call log."""
        self.calls: list[tuple[str, str]] = []

    def __call__(self, idea_id: str, text: str) -> str:
        """Record and return a synthetic path."""
        self.calls.append((idea_id, text))
        return "requests/demo.md"


def _make_live_ideas(
    tmp_path: Path,
    router: FakeRouter,
    vault: FakeVault,
    request: FakeRequest,
) -> object:
    """Import and call live_ideas inside the helper."""
    from control_center.backends.live_ideas import live_ideas

    return live_ideas(router, vault, tmp_path, request)


def test_start_frame_confirm(tmp_path: Path) -> None:
    """Start, frame, confirm returns confirmed with matching note and request."""
    router = FakeRouter(["1. Question?", FRAME_REPLY])
    vault = FakeVault()
    request = FakeRequest()

    ideas = _make_live_ideas(tmp_path, router, vault, request)

    start_view = ideas.start("My idea")
    assert start_view.state == "asking"

    frame_view = ideas.frame(start_view.id)
    assert frame_view.state == "framed"

    # No requests written before confirm
    assert len(request.calls) == 0
    # Note saved exactly once during frame
    assert len(vault.saved) == 1

    confirm_view = ideas.confirm(frame_view.id)
    assert confirm_view.state == "confirmed"

    # After confirm: note saved exactly once, request exactly once
    assert len(vault.saved) == 1
    assert len(request.calls) == 1

    # Request called with matching idea id
    req_id, _ = request.calls[0]
    assert req_id == confirm_view.id


def test_reopen_same_dir_still_confirmed(tmp_path: Path) -> None:
    """Reopen service on same temp data_dir, get(id) still confirmed."""
    router = FakeRouter(["1. Question?", FRAME_REPLY])
    vault = FakeVault()
    request = FakeRequest()

    ideas = _make_live_ideas(tmp_path, router, vault, request)

    start_view = ideas.start("My idea")
    ideas.frame(start_view.id)
    confirm_view = ideas.confirm(start_view.id)
    assert confirm_view.state == "confirmed"

    # Reopen on the same data_dir
    router2 = FakeRouter([])
    vault2 = FakeVault()
    request2 = FakeRequest()
    ideas2 = _make_live_ideas(tmp_path, router2, vault2, request2)

    reopened = ideas2.get(confirm_view.id)
    assert reopened.state == "confirmed"


def test_second_confirm_raises_conflict(tmp_path: Path) -> None:
    """Repeated confirm fails with ConflictError, with no extra writes."""
    router = FakeRouter(["1. Question?", FRAME_REPLY])
    vault = FakeVault()
    request = FakeRequest()

    ideas = _make_live_ideas(tmp_path, router, vault, request)

    start_view = ideas.start("My idea")
    ideas.frame(start_view.id)
    ideas.confirm(start_view.id)

    # No extra writes after confirm
    saved_count = len(vault.saved)
    req_count = len(request.calls)

    with pytest.raises(ConflictError):
        ideas.confirm(start_view.id)

    # No extra writes from the failed confirm
    assert len(vault.saved) == saved_count
    assert len(request.calls) == req_count
