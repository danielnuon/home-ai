"""Tests that framing sees and keeps the Owner's last answer, and how sessions are stored."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_chat import IdeaTurn
from aiplatform.jobs.idea_sessions import IdeaSession, IdeaSessions, to_json

GOOD = "PROBLEM: p\nASSUMPTION: a | TEST: t\nRECOMMENDATION: r"


class Bench:
    """Sessions with a planner that gives the queued replies and remembers what it was sent."""

    def __init__(self, store: Path) -> None:
        """No replies yet."""
        self.store = store
        self.replies: list[str] = []
        self.sent: list[str] = []
        self.sessions = IdeaSessions(
            store=store,
            ask=self.ask,
            save_note=lambda _name, _text: "drafts/x.md",
            write_request=lambda _sid, _text: "requests/x.md",
            now=lambda: datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        )

    def ask(self, messages: list[dict[str, str]]) -> str:
        """The next reply."""
        self.sent.append(messages[1]["content"])
        return self.replies.pop(0)

    def asked_twice(self) -> IdeaSession:
        """A session whose third round of questions waits for an answer."""
        self.replies = ["1. One?", "1. Two?", "1. Three?"]
        session = self.sessions.start("A made-up idea")
        session = self.sessions.answer(session.id, "first")
        return self.sessions.answer(session.id, "second")


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    """An empty store."""
    return Bench(tmp_path)


def test_the_last_answer_is_framed_and_kept(bench: Bench) -> None:
    """The planner reads it, and it is stored."""
    session = bench.asked_twice()
    bench.replies = [GOOD]
    framed = bench.sessions.answer(session.id, "third")
    assert framed.state == "framed"
    assert "third" in bench.sent[-1]
    assert framed.turns == (*session.turns, IdeaTurn("owner", "third"))
    assert bench.sessions.get(session.id) == framed


def test_frame_it_is_kept_too(bench: Bench) -> None:
    """Asking for the frame is an answer like any other."""
    bench.replies = ["1. One?", GOOD]
    session = bench.sessions.start("A made-up idea")
    framed = bench.sessions.answer(session.id, "frame it")
    assert framed.turns[-1] == IdeaTurn("owner", "frame it")


def test_a_failed_frame_can_be_answered_again(bench: Bench) -> None:
    """Nothing is stored, so the answer is not there twice."""
    session = bench.asked_twice()
    path = bench.store / f"{session.id}.json"
    before = path.read_bytes()
    bench.replies = ["nonsense", GOOD]
    with pytest.raises(ValueError, match="PROBLEM"):
        bench.sessions.answer(session.id, "third")
    assert path.read_bytes() == before
    framed = bench.sessions.answer(session.id, "third")
    assert [turn.text for turn in framed.turns].count("third") == 1


@pytest.mark.parametrize("name", ["idea-2026010{}-030405-abcdef.json", "{}.json\n"])
def test_recent_reads_only_names_this_module_makes(bench: Bench, name: str) -> None:
    """Not another alphabet's digit, nor a line break at the end."""
    good = "idea-20260102-030405-abcdef"
    session = IdeaSession(good, "A made-up idea")
    (bench.store / f"{good}.json").write_text(to_json(session))
    odd = bench.store / name.format("\u0661" if "2026" in name else "idea-20260103-030405-abcdef")
    odd.write_text(to_json(IdeaSession(odd.stem, "A made-up idea")))
    assert bench.sessions.recent(9) == [session]


def test_sessions_are_stored_as_utf8(bench: Bench) -> None:
    """Whatever the machine's own encoding is."""
    bench.replies = ["1. Où?", "1. Déjà?", GOOD]
    session = bench.sessions.start("Un café \U0001f600")
    bench.sessions.answer(session.id, "là")
    framed = bench.sessions.answer(session.id, "frame it")
    assert bench.sessions.confirm(session.id).idea == framed.idea == "Un café \U0001f600"
    assert "Un café \U0001f600" in (bench.store / f"{session.id}.json").read_bytes().decode()
