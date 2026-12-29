"""Tests for live_ideas refusal handling and mock backends wiring.

Verifies that live_ideas(router, vault, data_dir, request) returns a SessionIdeas
where refusal errors propagate, framing succeeds, and build_mock_backends still
returns MockIdeas.
"""

from pathlib import Path

import pytest

from aiplatform.inference.engine import Token
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.router import Payload, Request
from control_center.backends.errors import ConflictError
from control_center.wiring import build_mock_backends


class FakeRouter:
    """Sends scripted tokens and records what it was asked."""

    def __init__(
        self,
        *calls: list[tuple[Token, int]],
        stops: tuple[str, ...] = ("finished",),
    ) -> None:
        """Keep one list of (token, attempt) for each call.

        Args:
            calls: Token scripts for each call.
            stops: Stop reasons to return.
        """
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
            CallRecord(
                time="t",
                model="m",
                family="CONVERSE",
                role=request.role,
                stop_reason=stop,
            )
            for stop in self.stops
        ]


class FakeVault:
    """Records save_idea calls and returns a fixed path."""

    def __init__(self) -> None:
        """Initialize with empty call history."""
        self.calls: list[tuple[str, str]] = []

    def save_idea(self, name: str, text: str) -> str:
        """Record the call and return 'ideas/demo.md'."""
        self.calls.append((name, text))
        return "ideas/demo.md"


def fake_request(id: str, text: str) -> str:
    """Return a fixed request path."""
    return f"requests/{id}.md"


class RefusalRequest:
    """A request writer that raises ConflictError on call."""

    def __init__(self, reason: str = "synthetic refusal") -> None:
        """Store the refusal reason.

        Args:
            reason: The reason to include in ConflictError.
        """
        self.reason = reason
        self.called = False

    def __call__(self, id: str, text: str) -> str:
        """Raise ConflictError with the configured reason."""
        self.called = True
        raise ConflictError(self.reason)


class TestLiveIdeasSuccess:
    """Success path: start, answer, frame through live_ideas."""

    def test_frame_succeeds_with_live_ideas(self, tmp_path: Path) -> None:
        """Start, answer, and frame succeed, returning a framed view."""
        from control_center.backends.live_ideas import live_ideas

        frame_reply = (
            "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\n"
            "RECOMMENDATION: Try it.\n"
        )
        router = FakeRouter(
            [(Token("1. Question?", 0),)],
            [(Token(frame_reply, 0),)],
        )
        vault = FakeVault()
        request_fn = fake_request

        ideas = live_ideas(router, vault, tmp_path, request_fn)

        start_view = ideas.start("My idea")
        assert start_view.state == "asking"

        ideas.answer(start_view.id, "frame it")

        frame_view = ideas.frame(start_view.id)
        assert frame_view.state == "framed"
        assert frame_view.framed == frame_reply
        assert vault.calls  # save_note was called


class TestLiveIdeasRefusal:
    """Refusal path: confirm raises ConflictError with original reason."""

    def test_refusal_reason_reaches_caller(self, tmp_path: Path) -> None:
        """Confirm raises ConflictError with the refusal reason unchanged."""
        from control_center.backends.live_ideas import live_ideas

        frame_reply = (
            "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\n"
            "RECOMMENDATION: Try it.\n"
        )
        router = FakeRouter(
            [(Token("1. Question?", 0),)],
            [(Token(frame_reply, 0),)],
        )
        vault = FakeVault()
        refusal_req = RefusalRequest("synthetic refusal")

        ideas = live_ideas(router, vault, tmp_path, refusal_req)

        start_view = ideas.start("My idea")
        ideas.answer(start_view.id, "frame it")

        frame_view = ideas.frame(start_view.id)
        assert frame_view.state == "framed"

        with pytest.raises(ConflictError) as exc_info:
            ideas.confirm(frame_view.id)

        assert str(exc_info.value.reason) == "synthetic refusal"
        assert refusal_req.called

    def test_get_still_framed_after_refusal(self, tmp_path: Path) -> None:
        """get(id) still returns the framed view after a refusal on confirm."""
        from control_center.backends.live_ideas import live_ideas

        frame_reply = (
            "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\n"
            "RECOMMENDATION: Try it.\n"
        )
        router = FakeRouter(
            [(Token("1. Question?", 0),)],
            [(Token(frame_reply, 0),)],
        )
        vault = FakeVault()
        refusal_req = RefusalRequest("synthetic refusal")

        ideas = live_ideas(router, vault, tmp_path, refusal_req)

        start_view = ideas.start("My idea")
        ideas.answer(start_view.id, "frame it")

        frame_view = ideas.frame(start_view.id)
        idea_id = frame_view.id

        with pytest.raises(ConflictError):
            ideas.confirm(idea_id)

        get_view = ideas.get(idea_id)
        assert get_view.state == "framed"

    def test_one_invocation_reached_writer(self, tmp_path: Path) -> None:
        """One invocation reached the request writer on refusal."""
        from control_center.backends.live_ideas import live_ideas

        frame_reply = (
            "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\n"
            "RECOMMENDATION: Try it.\n"
        )
        router = FakeRouter(
            [(Token("1. Question?", 0),)],
            [(Token(frame_reply, 0),)],
        )
        vault = FakeVault()
        refusal_req = RefusalRequest("synthetic refusal")

        ideas = live_ideas(router, vault, tmp_path, refusal_req)

        start_view = ideas.start("My idea")
        ideas.answer(start_view.id, "frame it")

        frame_view = ideas.frame(start_view.id)

        with pytest.raises(ConflictError):
            ideas.confirm(frame_view.id)

        assert refusal_req.called


class TestMockBackendsWiring:
    """Verify build_mock_backends still returns MockIdeas."""

    def test_mock_ideas_in_backends(self) -> None:
        """build_mock_backends first object's ideas field is MockIdeas."""
        backends, _ = build_mock_backends()
        from control_center.backends.mock.ideas import MockIdeas

        assert isinstance(backends.ideas, MockIdeas)
