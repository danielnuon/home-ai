"""Tests for IdeaSessions.frame (is5-frame)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_chat import IdeaTurn
from aiplatform.jobs.idea_frame import frame_draft
from aiplatform.jobs.idea_sessions import (
    IdeaSession,
    IdeaSessions,
    frame_messages,
    note_text,
    parse_frame,
    to_json,
)

FIXED = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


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
        now=lambda: FIXED,
    )


def _start_asking_session(
    sessions: IdeaSessions,
    idea: str,
    turns: tuple[IdeaTurn, ...] = (),
) -> IdeaSession:
    """Create an asking session and save it."""
    session = IdeaSession(
        id=sessions._store.name,
        idea=idea,
        turns=turns,
        state="asking",
    )
    # Use a proper id
    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    session = IdeaSession(
        id=f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}",
        idea=idea,
        turns=turns,
        state="asking",
    )
    sessions._store.mkdir(parents=True, exist_ok=True)
    path = sessions._store / f"{session.id}.json"
    path.write_text(to_json(session))
    return session


# --- Test 1: well-formed framing reply ---


def test_frame_returns_framed_state(tmp_path: Path) -> None:
    """With a well-formed framing reply, frame returns state 'framed'."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    # Create an asking session
    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=(),
        state="asking",
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / f"{sid}.json").write_text(to_json(session))

    # Provide a well-formed framing reply
    reply = (
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app."
    )
    ask_replies.append(reply)

    result = sessions.frame(sid)

    assert result.state == "framed"
    assert result.note_rel == "drafts/x.md"

    # Check framed content
    problem, assumptions, recommendation = parse_frame(reply)
    expected_framed = frame_draft(problem, assumptions, recommendation)
    assert result.framed == expected_framed

    # Check save_note was called correctly
    assert len(save_note) == 1
    expected_note = note_text(session, expected_framed, FIXED)
    assert save_note[0] == (f"{sid}.md", expected_note)

    # Check ask received correct messages
    assert len(ask_calls) == 1
    expected_messages = frame_messages(idea, ())
    assert ask_calls[0] == expected_messages


# --- Test 2: messages ask received equal frame_messages ---


def test_frame_ask_receives_frame_messages(tmp_path: Path) -> None:
    """The messages ask received equal frame_messages(idea, turns)."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"
    turns = (IdeaTurn(role="owner", text="It should be simple."),)
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=turns,
        state="asking",
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / f"{sid}.json").write_text(to_json(session))

    reply = (
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app."
    )
    ask_replies.append(reply)

    sessions.frame(sid)

    expected_messages = frame_messages(idea, turns)
    assert ask_calls[0] == expected_messages


# --- Test 3: framing an already framed session ---


def test_frame_already_framed_replaces(tmp_path: Path) -> None:
    """Framing an already framed session asks again and replaces framed."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"

    # Create an already framed session
    old_framed = (
        "## Problem\n\nOld problem\n\n## Assumptions and tests\n\n"
        "1. Old | Test: old\n\n## Recommendation\n\nOld rec\n"
    )
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=(),
        state="framed",
        framed=old_framed,
        note_rel="drafts/old.md",
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / f"{sid}.json").write_text(to_json(session))

    # Provide a new framing reply
    reply = (
        "PROBLEM: Cat owners need a better way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a better cat tracker app."
    )
    ask_replies.append(reply)

    result = sessions.frame(sid)

    assert result.state == "framed"
    assert result.framed != old_framed

    # Check that ask was called again
    assert len(ask_calls) == 1

    # Check save_note was called
    assert len(save_note) == 1


# --- Test 4: unparseable reply ---


def test_frame_unparseable_raises(tmp_path: Path) -> None:
    """An unparseable reply raises ValueError, save_note is not called.

    The stored file is unchanged.

    """
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=(),
        state="asking",
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / f"{sid}.json").write_text(to_json(session))
    original_text = (tmp_path / f"{sid}.json").read_text()

    # Provide an unparseable reply (no PROBLEM, no RECOMMENDATION, no assumption)
    ask_replies.append("This is not a valid frame reply.")

    with pytest.raises(ValueError):
        sessions.frame(sid)

    # save_note should not have been called
    assert len(save_note) == 0

    # Stored file should be unchanged
    assert (tmp_path / f"{sid}.json").read_text() == original_text


# --- Test 5: confirmed session and unknown id ---


def test_frame_confirmed_raises_valueerror(tmp_path: Path) -> None:
    """A 'confirmed' session raises ValueError."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=(),
        state="confirmed",
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / f"{sid}.json").write_text(to_json(session))

    with pytest.raises(ValueError, match="confirmed"):
        sessions.frame(sid)


def test_frame_unknown_id_raises_keyerror(tmp_path: Path) -> None:
    """An unknown id raises KeyError."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)

    with pytest.raises(KeyError):
        sessions.frame("nonexistent-id")


# --- Test 6: answer("frame it") returns framed session ---


def test_answer_frame_it_returns_framed(tmp_path: Path) -> None:
    """answer('frame it') on an asking session now returns a framed session end to end."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=(),
        state="asking",
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / f"{sid}.json").write_text(to_json(session))

    # Provide a framing reply
    reply = (
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app."
    )
    ask_replies.append(reply)

    result = sessions.answer(sid, "frame it")

    assert result.state == "framed"
    assert result.framed != ""
    assert result.note_rel == "drafts/x.md"
