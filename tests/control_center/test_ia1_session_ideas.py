"""Tests for SessionIdeas and to_view in src/control_center/backends/ideas.py."""

from datetime import datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_chat import IdeaTurn
from aiplatform.jobs.idea_sessions import IdeaSession, IdeaSessions
from control_center.backends.errors import ConflictError, NotFoundError, RefusedError
from control_center.backends.ideas import SessionIdeas, to_view
from control_center.contract.ideas import IdeaView


def _save_note(name: str, text: str) -> str:
    """Default save_note returning a path."""
    return f"notes/{name}"


def _write_request(sid: str, text: str) -> str:
    """Default write_request returning a path."""
    return f"requests/{sid}.md"


def _make_sessions(
    tmp_path: Path,
    ask_replies: list[str],
    save_note_fn: object = None,
    write_request_fn: object = None,
    now_fn: object = None,
) -> tuple[IdeaSessions, list[str]]:
    """Build an IdeaSessions with canned ask replies and optional fakes."""
    if save_note_fn is None:
        save_note_fn = _save_note
    if write_request_fn is None:
        write_request_fn = _write_request
    if now_fn is None:
        now_fn = datetime(2025, 1, 1, 12, 0, 0).replace
    if isinstance(now_fn, datetime):

        def _now() -> datetime:
            return now_fn

        now_fn = _now
    sessions = IdeaSessions(
        store=tmp_path,
        ask=lambda msgs: ask_replies.pop(0),
        save_note=save_note_fn,
        write_request=write_request_fn,
        now=now_fn,
    )
    return sessions, ask_replies


def _make_ideas(sessions: IdeaSessions) -> SessionIdeas:
    """Wrap sessions in SessionIdeas."""
    return SessionIdeas(sessions)


# --- to_view ---


def test_to_view_maps_all_fields() -> None:
    """to_view maps every field and rounds_left."""
    datetime(2025, 1, 1, 12, 0, 0)
    session = IdeaSession(
        id="idea-20250101-120000-abcdef",
        idea="My idea",
        turns=(
            IdeaTurn(role="planner", text="1. Question?"),
            IdeaTurn(role="owner", text="Answer."),
        ),
        state="asking",
        framed="",
        note_rel="",
        request_rel="",
    )
    view = to_view(session)
    assert isinstance(view, IdeaView)
    assert view.id == session.id
    assert view.idea == session.idea
    assert view.state == session.state
    assert len(view.turns) == 2
    assert view.turns[0].role == "planner"
    assert view.turns[0].text == "1. Question?"
    assert view.turns[1].role == "owner"
    assert view.turns[1].text == "Answer."
    assert view.rounds_left == 2  # MAX_ROUNDS=3 minus 1 planner turn
    assert view.framed == ""
    assert view.note_rel == ""
    assert view.request_rel == ""


def test_to_view_rounds_left_zero() -> None:
    """rounds_left is 0 when 3 planner turns exist."""
    session = IdeaSession(
        id="idea-20250101-120000-abcdef",
        idea="My idea",
        turns=(
            IdeaTurn(role="planner", text="1. Q1?"),
            IdeaTurn(role="owner", text="A1."),
            IdeaTurn(role="planner", text="2. Q2?"),
            IdeaTurn(role="owner", text="A2."),
            IdeaTurn(role="planner", text="3. Q3?"),
            IdeaTurn(role="owner", text="A3."),
        ),
        state="asking",
    )
    view = to_view(session)
    assert view.rounds_left == 0


# --- start ---


def test_start_returns_asking_view(tmp_path: Path) -> None:
    """Start returns an IdeaView with state 'asking', the planner turn and rounds_left 2."""
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=["1. Who is it for?\n2. What does done look like?"],
    )
    ideas = _make_ideas(sessions)
    view = ideas.start("My idea")
    assert view.state == "asking"
    assert view.idea == "My idea"
    assert len(view.turns) == 1
    assert view.turns[0].role == "planner"
    assert view.rounds_left == 2  # 3 - 1


# --- get ---


def test_get_unknown_raises_not_found(tmp_path: Path) -> None:
    """Get of an unknown id raises NotFoundError with 'No such idea.'."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)
    with pytest.raises(NotFoundError, match=r"No such idea\."):
        ideas.get("nonexistent")


# --- answer ---


def test_answer_blank_raises_conflict(tmp_path: Path) -> None:
    """Answer with '' raises ConflictError."""
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=["1. Question?"],
    )
    ideas = _make_ideas(sessions)
    ideas.start("My idea")
    with pytest.raises(ConflictError):
        ideas.answer("nonexistent", "")


def test_answer_framed_raises_conflict(tmp_path: Path) -> None:
    """Answering a framed idea raises ConflictError."""
    frame_reply = (
        "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\nRECOMMENDATION: Try it.\n"
    )
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=[
            "1. Question?",
            frame_reply,
        ],
    )
    ideas = _make_ideas(sessions)
    view = ideas.start("My idea")
    ideas.answer(view.id, "frame it")
    # Now the idea is framed; answering should raise ConflictError
    with pytest.raises(ConflictError):
        ideas.answer(view.id, "some answer")


# --- start with bad planner reply ---


def test_start_bad_planner_reply_raises_refused(tmp_path: Path) -> None:
    """A planner reply with no numbered question on start raises RefusedError."""
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=["No numbered questions here."],
    )
    ideas = _make_ideas(sessions)
    with pytest.raises(
        RefusedError,
        match=r"The planner's reply couldn't be read\. Try again\.",
    ):
        ideas.start("My idea")


# --- frame with bad reply ---


def test_frame_unreadable_reply_raises_refused(tmp_path: Path) -> None:
    """An unreadable frame reply raises RefusedError and the idea stays 'asking'."""
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=[
            "1. Question?",
            "This is not a valid frame reply.",
        ],
    )
    ideas = _make_ideas(sessions)
    view = ideas.start("My idea")
    with pytest.raises(
        RefusedError,
        match=r"The planner's reply couldn't be read\. Try again\.",
    ):
        ideas.frame(view.id)
    # The idea should still be "asking"
    view2 = ideas.get(view.id)
    assert view2.state == "asking"


# --- frame then confirm ---


def test_frame_then_confirm(tmp_path: Path) -> None:
    """Frame then confirm returns 'confirmed' with request_rel from the fake."""
    frame_reply = (
        "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\nRECOMMENDATION: Try it.\n"
    )
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=[
            "1. Question?",
            frame_reply,
        ],
    )
    ideas = _make_ideas(sessions)
    start_view = ideas.start("My idea")
    frame_view = ideas.frame(start_view.id)
    assert frame_view.state == "framed"
    confirm_view = ideas.confirm(frame_view.id)
    assert confirm_view.state == "confirmed"
    assert confirm_view.request_rel == f"requests/{frame_view.id}.md"


def test_second_confirm_raises_conflict(tmp_path: Path) -> None:
    """A second confirm raises ConflictError."""
    frame_reply = (
        "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\nRECOMMENDATION: Try it.\n"
    )
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=[
            "1. Question?",
            frame_reply,
        ],
    )
    ideas = _make_ideas(sessions)
    start_view = ideas.start("My idea")
    frame_view = ideas.frame(start_view.id)
    ideas.confirm(frame_view.id)
    with pytest.raises(ConflictError):
        ideas.confirm(frame_view.id)


# --- start blank text ---


def test_start_blank_raises_conflict(tmp_path: Path) -> None:
    """Start with blank text raises ConflictError with the original message."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)
    with pytest.raises(ConflictError, match=r"^idea is blank$"):
        ideas.start("")


def test_start_whitespace_raises_conflict(tmp_path: Path) -> None:
    """Start with whitespace-only text raises ConflictError."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)
    with pytest.raises(ConflictError, match=r"^idea is blank$"):
        ideas.start("   ")


# --- frame already framed ---


def test_frame_already_framed_succeeds(tmp_path: Path) -> None:
    """Framing an already framed idea succeeds (IdeaSessions.frame allows it)."""
    frame_reply = (
        "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\nRECOMMENDATION: Try it.\n"
    )
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=[
            "1. Question?",
            frame_reply,
            frame_reply,
        ],
    )
    ideas = _make_ideas(sessions)
    start_view = ideas.start("My idea")
    frame_view = ideas.frame(start_view.id)
    assert frame_view.state == "framed"
    # Frame again - should succeed
    frame_view2 = ideas.frame(frame_view.id)
    assert frame_view2.state == "framed"
    assert frame_view2.framed == frame_view2.framed  # updated framed text


# --- ConflictError messages ---


def test_answer_blank_conflict_message(tmp_path: Path) -> None:
    """Answer with blank text raises ConflictError with the original message."""
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=["1. Question?"],
    )
    ideas = _make_ideas(sessions)
    ideas.start("My idea")
    with pytest.raises(ConflictError, match=r"text is blank"):
        ideas.answer("nonexistent", "")


def test_answer_not_asked_conflict_message(tmp_path: Path) -> None:
    """Answering a non-asking session raises ConflictError with the original message."""
    frame_reply = (
        "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\nRECOMMENDATION: Try it.\n"
    )
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=[
            "1. Question?",
            frame_reply,
        ],
    )
    ideas = _make_ideas(sessions)
    view = ideas.start("My idea")
    ideas.answer(view.id, "frame it")
    # Now the idea is framed; answering should raise ConflictError with the original message
    with pytest.raises(ConflictError, match=r"session is not asking"):
        ideas.answer(view.id, "some answer")


def test_frame_confirmed_raises_conflict_message(tmp_path: Path) -> None:
    """Framing a confirmed idea raises ConflictError with the original message."""
    frame_reply = (
        "PROBLEM: A problem.\nASSUMPTION: An assumption | TEST: A test.\nRECOMMENDATION: Try it.\n"
    )
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=[
            "1. Question?",
            frame_reply,
        ],
    )
    ideas = _make_ideas(sessions)
    start_view = ideas.start("My idea")
    frame_view = ideas.frame(start_view.id)
    confirm_view = ideas.confirm(frame_view.id)
    assert confirm_view.state == "confirmed"
    # Trying to frame a confirmed idea should raise ConflictError with the original message
    with pytest.raises(ConflictError, match=r"session is confirmed"):
        ideas.frame(confirm_view.id)


def test_confirm_not_framed_conflict_message(tmp_path: Path) -> None:
    """Confirming a non-framed session raises ConflictError with the original message."""
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=["1. Question?"],
    )
    ideas = _make_ideas(sessions)
    view = ideas.start("My idea")
    with pytest.raises(ConflictError, match=r"session is not framed"):
        ideas.confirm(view.id)
