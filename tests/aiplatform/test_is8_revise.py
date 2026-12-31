"""Tests for IdeaSessions.revise (is8-revise)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_chat import QUESTION_PROMPT, IdeaTurn
from aiplatform.jobs.idea_frame import frame_draft
from aiplatform.jobs.idea_sessions import (
    FRAME_PROMPT,
    REVISE_PROMPT,
    IdeaSession,
    IdeaSessions,
    frame_messages,
    note_text,
    parse_frame,
    to_json,
)
from aiplatform.personas import QUALITY_RULES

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


def _make_framed_session(
    sessions: IdeaSessions,
    idea: str,
    turns: tuple[IdeaTurn, ...] = (),
    framed: str = "",
) -> IdeaSession:
    """Create a framed session and save it."""
    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=turns,
        state="framed",
        framed=framed,
        note_rel="drafts/old.md",
    )
    sessions._store.mkdir(parents=True, exist_ok=True)
    path = sessions._store / f"{session.id}.json"
    path.write_text(to_json(session))
    return session


def _make_asking_session(
    sessions: IdeaSessions,
    idea: str,
    turns: tuple[IdeaTurn, ...] = (),
) -> IdeaSession:
    """Create an asking session and save it."""
    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=turns,
        state="asking",
    )
    sessions._store.mkdir(parents=True, exist_ok=True)
    path = sessions._store / f"{session.id}.json"
    path.write_text(to_json(session))
    return session


def _make_confirmed_session(
    sessions: IdeaSessions,
    idea: str,
    turns: tuple[IdeaTurn, ...] = (),
    framed: str = "",
) -> IdeaSession:
    """Create a confirmed session and save it."""
    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=turns,
        state="confirmed",
        framed=framed,
        note_rel="drafts/old.md",
    )
    sessions._store.mkdir(parents=True, exist_ok=True)
    path = sessions._store / f"{session.id}.json"
    path.write_text(to_json(session))
    return session


def from_json(text: str) -> IdeaSession:
    """Read a stored session back; the inverse of :func:`to_json`."""
    import json

    data = json.loads(text)
    turns = []
    for t in data.get("turns", []):
        turns.append(IdeaTurn(role=t["role"], text=t["text"]))
    return IdeaSession(
        id=data["id"],
        idea=data["idea"],
        turns=tuple(turns),
        state=data["state"],
        framed=data["framed"],
        note_rel=data["note_rel"],
        request_rel=data["request_rel"],
    )


# --- Test 1: revising a framed session returns state "framed" with new text ---


def test_revise_returns_framed_state(tmp_path: Path) -> None:
    """Revising a framed session returns state 'framed' with the new framed text."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    old_framed = (
        "## Problem\n\nCat owners need a tracker.\n\n## Assumptions and tests\n\n"
        "1. Cats wear collars | Test: Check if cat has collar\n\n"
        "## Recommendation\n\nBuild a cat tracker app."
    )
    session = _make_framed_session(sessions, idea, framed=old_framed)

    # Raw model reply for the new frame
    new_reply = (
        "PROBLEM: Cat owners need a GPS tracker.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a GPS cat tracker app."
    )
    ask_replies.append(new_reply)

    result = sessions.revise(session.id, "Add GPS tracking")

    # The framed result is the rendered version of the reply
    problem, assumptions, recommendation = parse_frame(new_reply)
    new_framed = frame_draft(problem, assumptions, recommendation)

    assert result.state == "framed"
    assert result.framed == new_framed
    assert result.note_rel == "drafts/x.md"

    # Turns: old ones, then planner turn with previous framed text, then owner turn
    expected_turns = (
        *session.turns,
        IdeaTurn(role="planner", text=old_framed),
        IdeaTurn(role="owner", text="Add GPS tracking"),
    )
    assert result.turns == expected_turns

    # Stored file holds the same
    stored = from_json((tmp_path / f"{session.id}.json").read_text())
    assert stored.state == "framed"
    assert stored.framed == new_framed
    assert stored.turns == expected_turns

    # --- Test 2: messages asked are exactly two with REVISE_PROMPT ---


def test_revise_messages(tmp_path: Path) -> None:
    """The messages asked are exactly two: system is REVISE_PROMPT.

    Second matches frame_messages.
    """
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    old_framed = (
        "## Problem\n\nCat owners need a tracker.\n\n## Assumptions and tests\n\n"
        "1. Cats wear collars | Test: Check if cat has collar\n\n"
        "## Recommendation\n\nBuild a cat tracker app."
    )
    session = _make_framed_session(sessions, idea, framed=old_framed)

    # Raw model reply for the new frame
    new_reply = (
        "PROBLEM: Cat owners need a GPS tracker.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a GPS cat tracker app."
    )
    ask_replies.append(new_reply)

    sessions.revise(session.id, "Add GPS tracking")

    assert len(ask_calls) == 1
    messages = ask_calls[0]
    assert len(messages) == 2

    # System message is REVISE_PROMPT
    assert messages[0] == {"role": "system", "content": REVISE_PROMPT}

    # Second message equals the second of frame_messages(idea, new turns)
    new_turns = (
        *session.turns,
        IdeaTurn(role="planner", text=old_framed),
        IdeaTurn(role="owner", text="Add GPS tracking"),
    )
    expected_messages = frame_messages(idea, new_turns)
    assert messages[1] == expected_messages[1]


# --- Test 3: save_note got correct args ---


def test_revise_save_note(tmp_path: Path) -> None:
    """save_note got f'{id}.md' and the note text with the new framed body."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    old_framed = (
        "## Problem\n\nCat owners need a tracker.\n\n## Assumptions and tests\n\n"
        "1. Cats wear collars | Test: Check if cat has collar\n\n"
        "## Recommendation\n\nBuild a cat tracker app."
    )
    session = _make_framed_session(sessions, idea, framed=old_framed)

    # Raw model reply for the new frame
    new_reply = (
        "PROBLEM: Cat owners need a GPS tracker.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a GPS cat tracker app."
    )
    ask_replies.append(new_reply)

    sessions.revise(session.id, "Add GPS tracking")

    problem, assumptions, recommendation = parse_frame(new_reply)
    new_framed = frame_draft(problem, assumptions, recommendation)

    assert len(save_note) == 1
    name, text = save_note[0]
    assert name == f"{session.id}.md"
    expected_note = note_text(session, new_framed, FIXED)
    assert text == expected_note


# --- Test 4: revising twice keeps both changes in order ---


def test_revise_twice(tmp_path: Path) -> None:
    """Revising twice keeps both changes in order."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    old_framed = (
        "## Problem\n\nCat owners need a tracker.\n\n## Assumptions and tests\n\n"
        "1. Cats wear collars | Test: Check if cat has collar\n\n"
        "## Recommendation\n\nBuild a cat tracker app."
    )
    session = _make_framed_session(sessions, idea, framed=old_framed)

    # Raw model replies for the two revisions
    reply_v1 = (
        "PROBLEM: Cat owners need a GPS tracker.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a GPS cat tracker app."
    )
    reply_v2 = (
        "PROBLEM: Cat owners need a GPS tracker with alerts.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a GPS cat tracker with alerts."
    )
    ask_replies.append(reply_v1)
    ask_replies.append(reply_v2)

    result1 = sessions.revise(session.id, "Add GPS tracking")
    problem1, assumptions1, recommendation1 = parse_frame(reply_v1)
    framed_v1 = frame_draft(problem1, assumptions1, recommendation1)
    assert result1.framed == framed_v1

    result2 = sessions.revise(result1.id, "Add alerts")
    problem2, assumptions2, recommendation2 = parse_frame(reply_v2)
    framed_v2 = frame_draft(problem2, assumptions2, recommendation2)

    assert result2.state == "framed"
    assert result2.framed == framed_v2
    # Turns: old ones, planner with v1, owner "Add GPS tracking",
    # planner with v1, owner "Add alerts"
    assert len(result2.turns) == 4

    # Stored file holds the same
    stored = from_json((tmp_path / f"{result2.id}.json").read_text())
    assert stored.framed == framed_v2
    assert len(stored.turns) == 4


# --- Test 5: blank/whitespace change raises ValueError ---


def test_revise_blank_text(tmp_path: Path) -> None:
    """A blank or whitespace-only change raises ValueError and never calls ask."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    old_framed = (
        "## Problem\n\nCat owners need a tracker.\n\n## Assumptions and tests\n\n"
        "1. Cats wear collars | Test: Check if cat has collar\n\n"
        "## Recommendation\n\nBuild a cat tracker app."
    )
    session = _make_framed_session(sessions, idea, framed=old_framed)

    with pytest.raises(ValueError, match="text is blank"):
        sessions.revise(session.id, "")

    assert len(ask_calls) == 0

    with pytest.raises(ValueError, match="text is blank"):
        sessions.revise(session.id, "   ")

    assert len(ask_calls) == 0


# --- Test 6: asking session raises ValueError ---


def test_revise_asking_session(tmp_path: Path) -> None:
    """An 'asking' session raises ValueError and never calls ask."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    session = _make_asking_session(sessions, idea)

    with pytest.raises(ValueError, match="session is not framed"):
        sessions.revise(session.id, "Add GPS tracking")

    assert len(ask_calls) == 0


# --- Test 7: confirmed session raises ValueError ---


def test_revise_confirmed_session(tmp_path: Path) -> None:
    """A 'confirmed' session raises ValueError and never calls ask."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    old_framed = (
        "## Problem\n\nCat owners need a tracker.\n\n## Assumptions and tests\n\n"
        "1. Cats wear collars | Test: Check if cat has collar\n\n"
        "## Recommendation\n\nBuild a cat tracker app."
    )
    session = _make_confirmed_session(sessions, idea, framed=old_framed)

    with pytest.raises(ValueError, match="session is not framed"):
        sessions.revise(session.id, "Add GPS tracking")

    assert len(ask_calls) == 0


# --- Test 8: unknown id raises KeyError ---


def test_revise_unknown_id(tmp_path: Path) -> None:
    """An unknown id raises KeyError."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)

    with pytest.raises(KeyError):
        sessions.revise("nonexistent", "Add GPS tracking")

    assert len(ask_calls) == 0


# --- Test 9: unparseable reply leaves stored file unchanged ---


def test_revise_unparseable_reply(tmp_path: Path) -> None:
    """A reply that can't be parsed leaves the stored file's bytes unchanged.

    Never calls save_note.
    """
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    old_framed = (
        "## Problem\n\nCat owners need a tracker.\n\n## Assumptions and tests\n\n"
        "1. Cats wear collars | Test: Check if cat has collar\n\n"
        "## Recommendation\n\nBuild a cat tracker app."
    )
    session = _make_framed_session(sessions, idea, framed=old_framed)

    # Save original bytes
    original_bytes = (tmp_path / f"{session.id}.json").read_bytes()

    # Provide an unparseable reply
    ask_replies.append("This is not a valid frame reply")

    with pytest.raises(ValueError):
        sessions.revise(session.id, "Add GPS tracking")

    # Stored file unchanged
    assert (tmp_path / f"{session.id}.json").read_bytes() == original_bytes
    assert len(save_note) == 0


# --- Test 10: ask raises RuntimeError leaves stored file unchanged ---


def test_revise_ask_raises(tmp_path: Path) -> None:
    """An ask that raises RuntimeError leaves the stored file's bytes unchanged.

    Never calls save_note.
    """
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    def ask(msgs: list[dict[str, str]]) -> str:
        ask_calls.append(msgs)
        raise RuntimeError("model error")

    store = tmp_path / "store"
    sessions = IdeaSessions(
        store=store,
        ask=ask,
        save_note=lambda name, text: save_note.append((name, text)) or "drafts/x.md",
        write_request=lambda sid, text: write_request.append((sid, text)) or "requests/x.md",
        now=lambda: FIXED,
    )
    idea = "A cool app for cats"

    old_framed = (
        "## Problem\n\nCat owners need a tracker.\n\n## Assumptions and tests\n\n"
        "1. Cats wear collars | Test: Check if cat has collar\n\n"
        "## Recommendation\n\nBuild a cat tracker app."
    )
    session = _make_framed_session(sessions, idea, framed=old_framed)

    # Save original bytes
    original_bytes = (tmp_path / "store" / f"{session.id}.json").read_bytes()

    with pytest.raises(RuntimeError):
        sessions.revise(session.id, "Add GPS tracking")

    # Stored file unchanged
    assert (tmp_path / "store" / f"{session.id}.json").read_bytes() == original_bytes
    assert len(save_note) == 0


def test_every_planner_prompt_ends_with_the_shared_rules():
    """Asking, framing and revising carry the rules every role shares, once and last."""
    for prompt in (QUESTION_PROMPT, FRAME_PROMPT, REVISE_PROMPT):
        assert prompt.endswith(f"\n\n{QUALITY_RULES}")
        assert prompt.count(QUALITY_RULES) == 1


# --- Test 11: frame still asks with FRAME_PROMPT ---


def test_frame_still_uses_frame_prompt(tmp_path: Path) -> None:
    """Frame still asks with FRAME_PROMPT."""
    ask_replies: list[str] = []
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"

    session = _make_asking_session(sessions, idea)

    reply = (
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app."
    )
    ask_replies.append(reply)

    sessions.frame(session.id)

    assert len(ask_calls) == 1
    messages = ask_calls[0]
    assert len(messages) == 2
    assert messages[0] == {"role": "system", "content": FRAME_PROMPT}
