"""Idea chats are stored in one step and privately; a damaged file is a plain message."""

import os
import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_sessions import IdeaSessions
from control_center.backends.errors import ConflictError
from control_center.backends.ideas import SessionIdeas

QUESTION = "1. Who is it for?"
NEXT = "1. How often?"
FRAME = (
    "PROBLEM: Plants die.\nASSUMPTION: People forget. | TEST: Ask five.\nRECOMMENDATION: Try it."
)


def _sessions(store: Path, *replies: str) -> IdeaSessions:
    """Sessions whose planner gives the replies in order."""
    left = list(replies)
    return IdeaSessions(
        store,
        lambda _messages: left.pop(0),
        lambda name, _text: f"ideas/{name}",
        lambda _id, _text: "sent",
        lambda: datetime(2026, 1, 2, tzinfo=UTC),
    )


def test_every_state_is_stored_privately_with_nothing_left_over(tmp_path: Path) -> None:
    """After each step the folder holds the one file, readable by this account only."""
    store = tmp_path / "ideas"
    sessions = _sessions(store, QUESTION, NEXT, FRAME)
    made = sessions.start("Water my plants")
    steps = [
        lambda: sessions.answer(made.id, "For me"),
        lambda: sessions.frame(made.id),
        lambda: sessions.confirm(made.id),
    ]
    assert stat.S_IMODE(store.stat().st_mode) == 0o700
    for step in [lambda: made, *steps]:
        stored = step()
        assert [p.name for p in store.iterdir()] == [f"{made.id}.json"]
        assert stat.S_IMODE((store / f"{made.id}.json").stat().st_mode) == 0o600
        assert sessions.get(made.id) == stored


def test_a_failed_write_keeps_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When the disk refuses, the conversation is as it was and no half file stays."""
    sessions = _sessions(tmp_path, QUESTION, NEXT)
    made = sessions.start("Water my plants")

    def full(_fd: int) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "fsync", full)
    with pytest.raises(OSError, match="disk full"):
        sessions.answer(made.id, "For me")
    assert sessions.get(made.id) == made
    assert [p.name for p in tmp_path.iterdir()] == [f"{made.id}.json"]


@pytest.mark.parametrize("damage", [b"", b"{", b"[]", b"\xff\xfe"])
def test_a_damaged_file_is_a_plain_message(tmp_path: Path, damage: bytes) -> None:
    """Opening it and changing it both say so, and the message holds nothing of the file."""
    sessions = _sessions(tmp_path, QUESTION)
    made = sessions.start("Water my plants")
    (tmp_path / f"{made.id}.json").write_bytes(damage)
    ideas = SessionIdeas(sessions)
    calls = [
        lambda: ideas.get(made.id),
        lambda: ideas.answer(made.id, "For me"),
        lambda: ideas.frame(made.id),
        lambda: ideas.revise(made.id, "Shorter"),
        lambda: ideas.confirm(made.id),
    ]
    for call in calls:
        with pytest.raises(ConflictError, match="damaged"):
            call()
