"""Tests for idea_sessions: new_id, to_json, from_json."""

import hashlib
import re
from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.jobs.idea_chat import ROLES, IdeaTurn
from aiplatform.jobs.idea_sessions import IdeaSession, from_json, new_id, to_json

FIXED = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def test_new_id_format() -> None:
    """new_id("x", fixed) is "idea-20260102-030405-" plus first 6 hex of sha256("x")."""
    expected = "idea-20260102-030405-" + hashlib.sha256(b"x").hexdigest()[:6]
    result = new_id("x", FIXED)
    assert result == expected
    assert result.startswith("idea-")
    assert result[0].isalnum()
    assert re.match(r"^[a-z0-9][a-z0-9-]{0,63}$", result)


def test_new_id_uniqueness() -> None:
    """Different ideas produce different ids."""
    id1 = new_id("idea one", FIXED)
    id2 = new_id("idea two", FIXED)
    assert id1 != id2


def test_roundtrip_two_turns() -> None:
    """to_json then from_json gives back an equal IdeaSession with two turns.

    State framed and non-ASCII.
    """
    session = IdeaSession(
        id="idea-20260102-030405-abcdef",
        idea="Build a coffee maker",
        turns=(
            IdeaTurn(role="planner", text="What kind?"),
            IdeaTurn(role="owner", text="A café-style espresso machine"),
        ),
        state="framed",
        framed="# Coffee Maker\n\ncafé notes",
        note_rel="notes/idea.md",
        request_rel="",
    )
    json_text = to_json(session)
    restored = from_json(json_text)
    assert restored == session


def test_to_json_ends_with_one_newline() -> None:
    """to_json output ends with one newline."""
    session = IdeaSession(id="x", idea="y")
    json_text = to_json(session)
    assert json_text.endswith("\n")
    assert not json_text.endswith("\n\n")


def test_to_json_has_version_1() -> None:
    """to_json output has "version": 1."""
    session = IdeaSession(id="x", idea="y")
    json_text = to_json(session)
    assert '"version": 1' in json_text


def test_from_json_empty_list() -> None:
    """from_json raises ValueError for "[]"."""
    with pytest.raises(ValueError):
        from_json("[]")


def test_from_json_version_2() -> None:
    """from_json raises ValueError for version 2."""
    data = (
        '{"version": 2, "id": "x", "idea": "y", "turns": [], '
        '"state": "asking", "framed": "", "note_rel": "", '
        '"request_rel": ""}'
    )
    with pytest.raises(ValueError):
        from_json(data)


def test_from_json_missing_idea() -> None:
    """from_json raises ValueError for a missing "idea"."""
    data = (
        '{"version": 1, "id": "x", "turns": [], '
        '"state": "asking", "framed": "", "note_rel": "", '
        '"request_rel": ""}'
    )
    with pytest.raises(ValueError):
        from_json(data)


def test_from_json_non_string_framed() -> None:
    """from_json raises ValueError for a non-string "framed"."""
    data = (
        '{"version": 1, "id": "x", "idea": "y", "turns": [], '
        '"state": "asking", "framed": 42, "note_rel": "", '
        '"request_rel": ""}'
    )
    with pytest.raises(ValueError):
        from_json(data)


def test_from_json_bad_role() -> None:
    """from_json raises ValueError for a turn role "admin"."""
    data = (
        '{"version": 1, "id": "x", "idea": "y", '
        '"turns": [{"role": "admin", "text": "zzsecret"}], '
        '"state": "asking", "framed": "", "note_rel": "", '
        '"request_rel": ""}'
    )
    with pytest.raises(ValueError):
        from_json(data)


def test_from_json_bad_state() -> None:
    """from_json raises ValueError for state "done"."""
    data = (
        '{"version": 1, "id": "x", "idea": "y", "turns": [], '
        '"state": "done", "framed": "", "note_rel": "", '
        '"request_rel": ""}'
    )
    with pytest.raises(ValueError):
        from_json(data)


def test_from_json_message_never_contains_bad_value() -> None:
    """The error message never contains the bad value (use a distinctive value like "zzsecret")."""
    # Test bad role
    data = (
        '{"version": 1, "id": "x", "idea": "y", '
        '"turns": [{"role": "admin", "text": "zzsecret"}], '
        '"state": "asking", "framed": "", "note_rel": "", '
        '"request_rel": ""}'
    )
    with pytest.raises(ValueError) as exc_info:
        from_json(data)
    assert "zzsecret" not in str(exc_info.value)

    # Test bad state
    data = (
        '{"version": 1, "id": "x", "idea": "y", "turns": [], '
        '"state": "zzsecret", "framed": "", "note_rel": "", '
        '"request_rel": ""}'
    )
    with pytest.raises(ValueError) as exc_info:
        from_json(data)
    assert "zzsecret" not in str(exc_info.value)

    # Test non-string framed (list containing "zzsecret")
    data = (
        '{"version": 1, "id": "x", "idea": "y", "turns": [], '
        '"state": "asking", "framed": ["zzsecret"], '
        '"note_rel": "", "request_rel": ""}'
    )
    with pytest.raises(ValueError) as exc_info:
        from_json(data)
    assert "zzsecret" not in str(exc_info.value)


@given(
    idea=st.text(min_size=1, max_size=200),
    turns=st.lists(
        st.tuples(
            st.sampled_from(ROLES),
            st.text(min_size=0, max_size=200),
        ),
        min_size=0,
        max_size=4,
    ),
)
def test_roundtrip_hypothesis(idea: str, turns: list[tuple[str, str]]) -> None:
    """from_json(to_json(s)) == s for any idea and up to 4 turns."""
    session = IdeaSession(
        id="idea-20260102-030405-abcdef",
        idea=idea,
        turns=tuple(IdeaTurn(role=r, text=t) for r, t in turns),
        state="framed",
        framed="framed text",
        note_rel="notes/idea.md",
        request_rel="requests/idea.md",
    )
    json_text = to_json(session)
    restored = from_json(json_text)
    assert restored == session
