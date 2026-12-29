"""Tests for SessionIdeas.recent and SessionIdeas.revise in src/control_center/backends/ideas.py."""

from datetime import datetime

import pytest

from aiplatform.jobs.idea_chat import IdeaTurn
from aiplatform.jobs.idea_sessions import IdeaSession, IdeaSessions
from control_center.backends.errors import ConflictError, NotFoundError, RefusedError
from control_center.backends.ideas import SessionIdeas
from control_center.contract import ideas as contract


def _save_note(name: str, text: str) -> str:
    """Default save_note returning a path."""
    return f"notes/{name}"


def _write_request(sid: str, text: str) -> str:
    """Default write_request returning a path."""
    return f"requests/{sid}.md"


def _make_sessions(
    tmp_path,
    ask_replies=None,
    save_note_fn=None,
    write_request_fn=None,
    now_fn=None,
):
    """Build an IdeaSessions with canned ask replies and optional fakes."""
    if ask_replies is None:
        ask_replies = []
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


# --- recent ---


def test_recent_empty_store(tmp_path) -> None:
    """Recent on an empty store gives an empty list."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    def mock_recent(limit: int):
        return []

    sessions.recent = mock_recent
    result = ideas.recent()
    assert result.ideas == []


def test_recent_two_ideas_newest_first(tmp_path) -> None:
    """Two ideas come newest first with id, title and state only."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    session1 = IdeaSession(
        id="idea-20250101-100000-aaaaaa",
        idea="First idea\nA second line.",
        state="asking",
    )
    session2 = IdeaSession(
        id="idea-20250102-100000-bbbbbb",
        idea="Second idea\nAnother line.",
        state="framed",
    )

    def mock_recent(limit: int):
        return [session2, session1]

    sessions.recent = mock_recent
    result = ideas.recent()
    assert len(result.ideas) == 2
    assert result.ideas[0].id == "idea-20250102-100000-bbbbbb"
    assert result.ideas[0].title == "Second idea"
    assert result.ideas[0].state == "framed"
    assert result.ideas[1].id == "idea-20250101-100000-aaaaaa"
    assert result.ideas[1].title == "First idea"
    assert result.ideas[1].state == "asking"


def test_recent_title_first_non_blank_line_cut_to_80(tmp_path) -> None:
    """The title is the first line with text in it, cut to 80 characters."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    long_title = "A" * 100
    session = IdeaSession(
        id="idea-20250101-100000-aaaaaa",
        idea="\n\n" + long_title + "\nmore",
        state="asking",
    )

    def mock_recent(limit: int):
        return [session]

    sessions.recent = mock_recent
    result = ideas.recent()
    assert len(result.ideas) == 1
    assert result.ideas[0].title == long_title[:80]


def test_recent_asks_for_ideas_shown(tmp_path) -> None:
    """Recent asks for IDEAS_SHOWN sessions (a fake session store that records limit)."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    recorded_limit = []

    def mock_recent(limit: int):
        recorded_limit.append(limit)
        return []

    sessions.recent = mock_recent
    ideas.recent()
    assert recorded_limit == [contract.IDEAS_SHOWN]


# --- revise ---


def test_revise_framed_returns_new_framed_and_turns(tmp_path) -> None:
    """Revise of a framed idea returns the new framed text and both new turns."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    old_session = IdeaSession(
        id="idea-20250101-100000-aaaaaa",
        idea="My idea",
        turns=(
            IdeaTurn(role="planner", text="1. Question?"),
            IdeaTurn(role="owner", text="frame it"),
        ),
        state="framed",
        framed="PROBLEM: Old problem.\n",
    )

    new_session = IdeaSession(
        id="idea-20250101-100000-aaaaaa",
        idea="My idea",
        turns=(
            IdeaTurn(role="planner", text="1. Question?"),
            IdeaTurn(role="owner", text="frame it"),
            IdeaTurn(role="planner", text="PROBLEM: Old problem.\n"),
            IdeaTurn(role="owner", text="changed"),
        ),
        state="framed",
        framed="PROBLEM: New problem.\n",
    )

    def mock_get(session_id: str):
        return old_session

    def mock_revise(session_id: str, text: str):
        assert text == "changed"
        return new_session

    sessions.get = mock_get
    sessions.revise = mock_revise
    result = ideas.revise("idea-20250101-100000-aaaaaa", "changed")
    assert result.state == "framed"
    assert result.framed == "PROBLEM: New problem.\n"
    assert len(result.turns) == 4
    assert result.turns[2].role == "planner"
    assert result.turns[3].role == "owner"


def test_revise_asked_raises_conflict(tmp_path) -> None:
    """Revise of an asking idea raises ConflictError."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    old_session = IdeaSession(
        id="idea-20250101-100000-aaaaaa",
        idea="My idea",
        state="asking",
    )

    def mock_get(session_id: str):
        return old_session

    sessions.get = mock_get
    with pytest.raises(ConflictError):
        ideas.revise("idea-20250101-100000-aaaaaa", "changed")


def test_revise_confirmed_raises_conflict(tmp_path) -> None:
    """Revise of a confirmed idea raises ConflictError."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    old_session = IdeaSession(
        id="idea-20250101-100000-aaaaaa",
        idea="My idea",
        state="confirmed",
    )

    def mock_get(session_id: str):
        return old_session

    sessions.get = mock_get
    with pytest.raises(ConflictError):
        ideas.revise("idea-20250101-100000-aaaaaa", "changed")


def test_revise_blank_raises_conflict(tmp_path) -> None:
    """Revise of a framed idea with a blank change raises ConflictError."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    old_session = IdeaSession(
        id="idea-20250101-100000-aaaaaa",
        idea="My idea",
        state="framed",
        framed="PROBLEM: Old problem.\n",
    )

    calls = []

    def mock_get(session_id: str):
        calls.append("get")
        return old_session

    def mock_revise(session_id: str, text: str):
        calls.append("revise")
        return old_session

    sessions.get = mock_get
    sessions.revise = mock_revise
    with pytest.raises(ConflictError):
        ideas.revise("idea-20250101-100000-aaaaaa", "")
    # get is not called when text is blank
    assert calls == []


def test_revise_unknown_id_raises_not_found(tmp_path) -> None:
    """An unknown id raises NotFoundError("No such idea.")."""
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    def mock_get(session_id: str):
        raise KeyError(session_id)

    sessions.get = mock_get
    with pytest.raises(NotFoundError, match=r"No such idea\."):
        ideas.revise("nonexistent", "changed")


def test_revise_bad_reply_raises_refused(tmp_path) -> None:
    """A reply that can't be read raises RefusedError.

    ``get`` still returns the earlier framed text.
    """
    sessions, _ = _make_sessions(tmp_path, ask_replies=[])
    ideas = _make_ideas(sessions)

    old_session = IdeaSession(
        id="idea-20250101-100000-aaaaaa",
        idea="My idea",
        state="framed",
        framed="PROBLEM: Old problem.\n",
    )

    def mock_get(session_id: str):
        return old_session

    def mock_revise(session_id: str, text: str):
        raise ValueError("unreadable reply")

    sessions.get = mock_get
    sessions.revise = mock_revise
    with pytest.raises(
        RefusedError,
        match=r"The planner's reply couldn't be read\. Try again\.",
    ):
        ideas.revise("idea-20250101-100000-aaaaaa", "changed")
    # get still returns the earlier framed text
    result = ideas.get("idea-20250101-100000-aaaaaa")
    assert result.framed == "PROBLEM: Old problem.\n"
