"""Tests for IdeaSessions.get and IdeaSessions.start (is3-start-get)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_chat import question_messages
from aiplatform.jobs.idea_sessions import IdeaSessions


def _now() -> datetime:
    return datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def _make_ask(replies: list[str]) -> tuple[list[list[dict[str, str]]], callable]:
    """Return (ask, recorded_messages) where ask pops from replies."""
    recorded: list[list[dict[str, str]]] = []

    def ask(messages: list[dict[str, str]]) -> str:
        recorded.append(messages)
        return replies.pop(0)

    return recorded, ask


def _make_save_note() -> tuple[list[tuple[str, str]], callable]:
    """Return (recorded, save_note) that records args and returns 'drafts/x.md'."""
    recorded: list[tuple[str, str]] = []

    def save_note(file_name: str, note_text: str) -> str:
        recorded.append((file_name, note_text))
        return "drafts/x.md"

    return recorded, save_note


def _make_write_request() -> tuple[list[tuple[str, str]], callable]:
    """Return (recorded, write_request) that records args and returns 'requests/x.md'."""
    recorded: list[tuple[str, str]] = []

    def write_request(session_id: str, request_text: str) -> str:
        recorded.append((session_id, request_text))
        return "requests/x.md"

    return recorded, write_request


class TestStart:
    """Tests for IdeaSessions.start."""

    def test_start_returns_asking_session_with_planner_turn(self, tmp_path: Path) -> None:
        """Start('Track my reading') with canned reply returns a session in 'asking'."""
        _recorded, ask = _make_ask(["1. Who?\n2. How often?"])
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=tmp_path,
            ask=ask,
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )
        session = sessions.start("Track my reading")

        assert session.state == "asking"
        assert session.idea == "Track my reading"
        assert len(session.turns) == 1
        assert session.turns[0].role == "planner"
        assert session.turns[0].text == "1. Who?\n2. How often?"

    def test_start_saves_session_file(self, tmp_path: Path) -> None:
        """Start saves a <store>/<id>.json file."""
        _recorded, ask = _make_ask(["1. Who?\n2. How often?"])
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=tmp_path,
            ask=ask,
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )
        session = sessions.start("Track my reading")

        id_ = session.id
        assert (tmp_path / f"{id_}.json").exists()

    def test_get_returns_equal_session(self, tmp_path: Path) -> None:
        """get(id) returns a session equal to the one returned by start."""
        _recorded, ask = _make_ask(["1. Who?\n2. How often?"])
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=tmp_path,
            ask=ask,
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )
        session = sessions.start("Track my reading")
        loaded = sessions.get(session.id)

        assert loaded == session

    def test_ask_received_correct_messages(self, tmp_path: Path) -> None:
        """The messages ask received equal idea_chat.question_messages(idea, [])."""
        recorded, ask = _make_ask(["1. Who?\n2. How often?"])
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=tmp_path,
            ask=ask,
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )
        sessions.start("Track my reading")

        expected = question_messages("Track my reading", [])
        assert recorded[0] == expected

    def test_start_blank_idea_raises_valueerror(self, tmp_path: Path) -> None:
        """start('  ') raises ValueError and ask is never called."""
        recorded, ask = _make_ask([])
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=tmp_path,
            ask=ask,
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )

        with pytest.raises(ValueError):
            sessions.start("  ")

        assert len(recorded) == 0

    def test_start_no_numbered_line_raises_valueerror(self, tmp_path: Path) -> None:
        """A reply with no numbered line raises ValueError and no file is written."""
        _recorded, ask = _make_ask(["No questions here."])
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=tmp_path,
            ask=ask,
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )

        with pytest.raises(ValueError):
            sessions.start("Track my reading")

        assert len(list(tmp_path.iterdir())) == 0

    def test_start_creates_store_folder(self, tmp_path: Path) -> None:
        """The store folder is created when missing."""
        store = tmp_path / "new_store"
        assert not store.exists()

        _recorded, ask = _make_ask(["1. Who?\n2. How often?"])
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=store,
            ask=ask,
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )
        sessions.start("Track my reading")

        assert store.exists()


class TestGet:
    """Tests for IdeaSessions.get."""

    def test_get_keyerror_for_dotdot_path(self, tmp_path: Path) -> None:
        """Get raises KeyError for '../x'."""
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=tmp_path,
            ask=lambda msgs: "",
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )

        with pytest.raises(KeyError):
            sessions.get("../x")

    def test_get_keyerror_for_uppercase_id(self, tmp_path: Path) -> None:
        """Get raises KeyError for 'IDEA-1'."""
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=tmp_path,
            ask=lambda msgs: "",
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )

        with pytest.raises(KeyError):
            sessions.get("IDEA-1")

    def test_get_keyerror_for_unknown_well_formed_id(self, tmp_path: Path) -> None:
        """Get raises KeyError for an unknown well-formed id."""
        _, save_note = _make_save_note()
        _, write_request = _make_write_request()

        sessions = IdeaSessions(
            store=tmp_path,
            ask=lambda msgs: "",
            save_note=save_note,
            write_request=write_request,
            now=_now,
        )

        with pytest.raises(KeyError):
            sessions.get("abc-def-123456")
