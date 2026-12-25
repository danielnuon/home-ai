"""Tests for IdeaSessions.answer (is4-answer)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_chat import IdeaTurn, question_messages
from aiplatform.jobs.idea_sessions import (
    IdeaSession,
    IdeaSessions,
    from_json,
    to_json,
)


def _now() -> datetime:
    return datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def _make_sessions(
    store: Path,
    ask_replies: list[str],
    ask_calls: list,
    save_note: list,
    write_request: list,
) -> IdeaSessions:
    def ask(msgs: list[dict[str, str]]) -> str:
        ask_calls.append(msgs)
        return ask_replies.pop(0)

    return IdeaSessions(
        store=store,
        ask=ask,
        save_note=lambda name, text: save_note.append((name, text)) or "drafts/x.md",
        write_request=lambda sid, text: write_request.append((sid, text)) or "requests/x.md",
        now=_now,
    )


class _FrameMarker(IdeaSession):
    """Marker returned by an overridden framing step."""


class _FrameOverridingSessions(IdeaSessions):
    """Subclass that overrides the framing step to return a marker session."""

    def _frame_session(
        self,
        session: IdeaSession,
        session_id: str,
        messages: list[dict[str, str]],
        turns: tuple[IdeaTurn, ...] | None = None,
    ) -> IdeaSession:
        return _FrameMarker(
            id=session_id,
            idea="",
            turns=(),
            state="framed",
        )


def _start_session(sessions: IdeaSessions, idea: str) -> IdeaSession:
    """Start a session and return it."""
    return sessions.start(idea)


# --- Test 1: normal answer flow ---


def test_answer_appends_owner_and_planner(tmp_path: Path) -> None:
    """An answer appends an owner turn, asks again and appends the planner turn.

    The saved file matches.
    """
    ask_replies: list[str] = []
    ask_calls: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, [], [])
    idea = "A cool app for cats"

    # Provide a reply for the initial start call
    ask_replies.append("1. What is the main feature?")
    session = _start_session(sessions, idea)

    # First answer: normal flow
    ask_replies.append("1. What is the main feature?")
    answer = sessions.answer(session.id, "It tracks cat food")

    # Verify owner turn was appended
    assert len(answer.turns) == 3
    assert answer.turns[0].role == "planner"
    assert answer.turns[1].role == "owner"
    assert answer.turns[1].text == "It tracks cat food"
    assert answer.turns[2].role == "planner"
    assert answer.turns[2].text == "1. What is the main feature?"

    # Verify ask was called with correct messages
    assert len(ask_calls) == 2
    # The second ask call includes the initial planner turn + the owner turn
    expected_msgs = question_messages(
        idea,
        (
            IdeaTurn(role="planner", text="1. What is the main feature?"),
            IdeaTurn(role="owner", text="It tracks cat food"),
        ),
    )
    assert ask_calls[1] == expected_msgs

    # Verify saved file matches
    stored = from_json((tmp_path / f"{session.id}.json").read_text())
    assert stored.id == answer.id
    assert stored.turns == answer.turns
    assert stored.state == "asking"


# --- Test 2: frame it variants ---


def test_frame_it_variants(tmp_path: Path) -> None:
    """Frame it variants hand off to frame without calling ask."""
    idea = "A cool app for cats"

    for text in ("frame it", " Frame it! ", "FRAME IT."):
        ask_replies: list[str] = []
        ask_calls: list = []

        sessions = _make_sessions(tmp_path, ask_replies, ask_calls, [], [])

        # Provide a reply for the initial start call
        ask_replies.append("1. What is the main feature?")
        _start_session(sessions, idea)

        # Use a frame-overriding subclass for the answer
        class _FS(_FrameOverridingSessions):
            pass

        fs = _FS(
            store=tmp_path,
            ask=lambda msgs: "1. Question?",
            save_note=lambda name, text: [],
            write_request=lambda sid, text: [],
            now=_now,
        )

        # Start a new session in the frame-overriding sessions
        fs_ask_replies: list[str] = ["1. Question?"]
        fs_ask_calls: list = []

        def fs_ask(msgs: list[dict[str, str]], _calls=fs_ask_calls, _replies=fs_ask_replies) -> str:
            _calls.append(msgs)
            return _replies.pop(0)

        fs._ask = fs_ask
        fs_session = fs.start(idea)

        # Record how many ask calls were made during start
        ask_count_before = len(fs_ask_calls)

        result = fs.answer(fs_session.id, text)

        # Should be a marker session (frame was called)
        assert isinstance(result, _FrameMarker)
        # ask should not have been called for the answer (only for start)
        assert len(fs_ask_calls) == ask_count_before


# --- Test 3: rounds_left 0 triggers frame ---


def test_rounds_left_zero_triggers_frame(tmp_path: Path) -> None:
    """After three rounds, the next answer hands off to frame without calling ask."""

    class _FS(_FrameOverridingSessions):
        pass

    fs = _FS(
        store=tmp_path,
        ask=lambda msgs: "1. Question?",
        save_note=lambda name, text: [],
        write_request=lambda sid, text: [],
        now=_now,
    )

    # Start session (1 planner turn)
    session = fs.start("A cool app")

    # Answer 3 times to use up all rounds
    for i in range(3):
        session = fs.answer(session.id, f"Answer {i + 1}")

    # After 3 rounds, rounds_left should be 0
    # The 4th answer should trigger frame
    session = fs.answer(session.id, "Final answer")

    assert isinstance(session, _FrameMarker)


# --- Test 4: error cases ---


def test_blank_text_raises_valueerror(tmp_path: Path) -> None:
    """Blank text raises ValueError."""
    ask_replies: list[str] = []
    ask_calls: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, [], [])
    ask_replies.append("1. What is the main feature?")
    session = _start_session(sessions, "A cool app")

    with pytest.raises(ValueError, match="text is blank"):
        sessions.answer(session.id, "   ")

    with pytest.raises(ValueError, match="text is blank"):
        sessions.answer(session.id, "")


def test_framed_session_raises_valueerror(tmp_path: Path) -> None:
    """A "framed" session raises ValueError."""
    ask_replies: list[str] = []
    ask_calls: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, [], [])
    ask_replies.append("1. What is the main feature?")
    session = _start_session(sessions, "A cool app")

    # Manually create a framed session
    framed = IdeaSession(
        id=session.id,
        idea=session.idea,
        turns=session.turns,
        state="framed",
        framed="## Problem\n\nTest\n",
    )
    (tmp_path / f"{session.id}.json").write_text(to_json(framed))

    with pytest.raises(ValueError, match="session is not asking"):
        sessions.answer(session.id, "Some text")


def test_unknown_id_raises_keyerror(tmp_path: Path) -> None:
    """An unknown id raises KeyError."""
    ask_replies: list[str] = []
    ask_calls: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, [], [])

    with pytest.raises(KeyError):
        sessions.answer("nonexistent-id", "Some text")


# --- Test 5: ask RuntimeError propagates, file unchanged ---


def test_ask_runtime_error_propagates(tmp_path: Path) -> None:
    """If ask raises RuntimeError, the error propagates and the stored file is unchanged."""
    ask_calls: list = []

    def ask(msgs: list[dict[str, str]]) -> str:
        ask_calls.append(msgs)
        raise RuntimeError("model is down")

    sessions = IdeaSessions(
        store=tmp_path,
        ask=ask,
        save_note=lambda name, text: [],
        write_request=lambda sid, text: [],
        now=_now,
    )

    # Pre-create a session file so start doesn't need ask
    session = IdeaSession(
        id="idea-20260102-030405-de2eed",
        idea="A cool app",
        turns=(IdeaTurn(role="planner", text="1. Question?"),),
        state="asking",
    )
    (tmp_path / f"{session.id}.json").write_text(to_json(session))

    # Read the original file
    original_text = (tmp_path / f"{session.id}.json").read_text()

    with pytest.raises(RuntimeError, match="model is down"):
        sessions.answer(session.id, "Some answer")

    # File should be unchanged
    assert (tmp_path / f"{session.id}.json").read_text() == original_text
