"""Tests for IdeaSessions.confirm (is6-confirm)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_chat import request_text
from aiplatform.jobs.idea_sessions import IdeaSession, IdeaSessions, to_json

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


def _save_framed_session(
    tmp_path: Path,
    idea: str,
    framed: str,
) -> tuple[str, IdeaSession]:
    """Save a framed session and return (id, session)."""
    import hashlib

    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    sid = f"idea-{FIXED.strftime('%Y%m%d-%H%M%S')}-{h}"
    session = IdeaSession(
        id=sid,
        idea=idea,
        turns=(),
        state="framed",
        framed=framed,
        note_rel="drafts/x.md",
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / f"{sid}.json").write_text(to_json(session))
    return sid, session


# --- Test 1: confirm on a framed session ---


def test_confirm_framed_session(tmp_path: Path) -> None:
    """Confirm on a framed session calls write_request once and returns confirmed."""
    ask_replies: list[str] = [
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app.",
    ]
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"
    framed = (
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app."
    )

    sid, _session = _save_framed_session(tmp_path, idea, framed)

    result = sessions.confirm(sid)

    assert result.state == "confirmed"
    assert result.request_rel == "requests/x.md"
    assert len(write_request) == 1
    req_sid, req_text = write_request[0]
    assert req_sid == sid
    expected = request_text(framed, sid)
    assert req_text == expected

    # Stored file matches
    stored = sessions.get(sid)
    assert stored.state == "confirmed"
    assert stored.request_rel == "requests/x.md"


# --- Test 2: second confirm raises ValueError ---


def test_second_confirm_raises(tmp_path: Path) -> None:
    """A second confirm raises ValueError and write_request is not called again."""
    ask_replies: list[str] = [
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app.",
    ]
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "A cool app for cats"
    framed = (
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app."
    )

    sid, _session = _save_framed_session(tmp_path, idea, framed)

    # First confirm succeeds
    sessions.confirm(sid)
    assert len(write_request) == 1

    # Second confirm raises ValueError
    with pytest.raises(ValueError, match="not framed"):
        sessions.confirm(sid)

    # write_request was not called again
    assert len(write_request) == 1


# --- Test 3: confirming an asking session raises ValueError ---


def test_confirm_asking_session_raises(tmp_path: Path) -> None:
    """Confirming an 'asking' session raises ValueError."""
    ask_replies: list[str] = [
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app.",
    ]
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

    with pytest.raises(ValueError, match="not framed"):
        sessions.confirm(sid)

    # write_request was not called
    assert len(write_request) == 0


# --- Test 4: unknown id raises KeyError ---


def test_confirm_unknown_id_raises(tmp_path: Path) -> None:
    """An unknown id raises KeyError."""
    ask_replies: list[str] = [
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app.",
    ]
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)

    with pytest.raises(KeyError):
        sessions.confirm("nonexistent-id")


# --- Test 5: write_request OSError propagates ---


def test_write_request_os_error_propagates(tmp_path: Path) -> None:
    """If write_request raises OSError, it propagates and the session stays 'framed'."""
    ask_replies: list[str] = [
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app.",
    ]
    ask_calls: list = []
    save_note: list = []

    def failing_write_request(sid: str, text: str) -> str:
        raise OSError("disk full")

    def ask(msgs: list[dict[str, str]]) -> str:
        ask_calls.append(msgs)
        return ask_replies.pop(0)

    sessions = IdeaSessions(
        store=tmp_path,
        ask=ask,
        save_note=lambda name, text: save_note.append((name, text)) or "drafts/x.md",
        write_request=failing_write_request,
        now=lambda: FIXED,
    )
    idea = "A cool app for cats"
    framed = (
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app."
    )

    sid, _session = _save_framed_session(tmp_path, idea, framed)

    with pytest.raises(OSError, match="disk full"):
        sessions.confirm(sid)

    # Session stays "framed"
    stored = sessions.get(sid)
    assert stored.state == "framed"


# --- Test 6: full run ---


def test_full_run(tmp_path: Path) -> None:
    """A full run: start, answer once, answer 'frame it', confirm, using only the fakes."""
    ask_replies: list[str] = [
        "1. What problem does this solve?\n2. Who is the user?",
        "1. It solves X.\n2. Developers.",
        "PROBLEM: Cat owners need a way to track their cats.\n"
        "ASSUMPTION: Cats wear collars | TEST: Check if cat has collar\n"
        "RECOMMENDATION: Build a cat tracker app.",
    ]
    ask_calls: list = []
    save_note: list = []
    write_request: list = []

    sessions = _make_sessions(tmp_path, ask_replies, ask_calls, save_note, write_request)
    idea = "My cool idea"

    # Step 1: start
    session = sessions.start(idea)
    assert session.state == "asking"
    sid = session.id

    # Step 2: answer once (not "frame it", so another question round)
    session = sessions.answer(sid, "It solves X.")
    assert session.state == "asking"

    # Step 3: answer "frame it"
    session = sessions.answer(sid, "frame it")
    assert session.state == "framed"

    # Step 4: confirm
    result = sessions.confirm(sid)
    assert result.state == "confirmed"
    assert result.request_rel == "requests/x.md"

    # Verify write_request was called
    assert len(write_request) == 1
    req_sid, req_text = write_request[0]
    assert req_sid == sid
    expected = request_text(session.framed, sid)
    assert req_text == expected

    # Verify save_note was called during framing
    assert len(save_note) == 1
    note_file, _note_text = save_note[0]
    assert note_file == f"{sid}.md"
