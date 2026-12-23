"""Tests for frame_messages, parse_frame and note_text in idea_sessions."""

import json
from datetime import UTC, datetime

import pytest

from aiplatform.jobs.idea_chat import IdeaTurn
from aiplatform.jobs.idea_sessions import (
    FRAME_PROMPT,
    IdeaSession,
    frame_messages,
    note_text,
    parse_frame,
)

FIXED_DT = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def _make_session(
    *,
    idea: str = "Build a toaster that tweets",
    turns: tuple[IdeaTurn, ...] = (),
) -> IdeaSession:
    return IdeaSession(
        id="idea-20260102-030405-abcdef",
        idea=idea,
        turns=turns,
    )


# -- frame_messages --


def test_frame_messages_structure() -> None:
    """frame_messages gives a system message equal to FRAME_PROMPT and a user message."""
    turns = (
        IdeaTurn(role="owner", text="I want a toaster"),
        IdeaTurn(role="planner", text="What kind?"),
    )
    msgs = frame_messages("Build a toaster", turns)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"] == FRAME_PROMPT
    user_data = json.loads(msgs[1]["content"])
    assert user_data["idea"] == "Build a toaster"
    assert user_data["turns"] == [
        {"role": "owner", "text": "I want a toaster"},
        {"role": "planner", "text": "What kind?"},
    ]


def test_frame_messages_separators_compact() -> None:
    """Separators are compact (no spaces after : or ,)."""
    msgs = frame_messages("idea", ())
    user_content = msgs[1]["content"]
    # Compact separators means no space after : or ,
    assert ": " not in user_content.split('"idea"')[1].split('"turns"')[0]


def test_frame_messages_blank_idea_raises() -> None:
    """frame_messages raises ValueError for blank idea."""
    with pytest.raises(ValueError):
        frame_messages("  ", ())


# -- parse_frame --


def test_parse_frame_basic() -> None:
    """parse_frame reads a well-formed reply with two assumptions."""
    reply = (
        "PROBLEM: Toasters are slow.\n"
        "\n"
        "ASSUMPTION: Users want speed | TEST: measure time\n"
        "ASSUMPTION: WiFi is available | TEST: ping gateway\n"
        "\n"
        "RECOMMENDATION: Add a network chip."
    )
    problem, assumptions, rec = parse_frame(reply)
    assert problem == "Toasters are slow."
    assert len(assumptions) == 2
    assert assumptions[0] == ("Users want speed", "measure time")
    assert assumptions[1] == ("WiFi is available", "ping gateway")
    assert rec == "Add a network chip."


def test_parse_frame_prefixes_lowercase() -> None:
    """Lowercase prefixes also work."""
    reply = (
        "problem: slow toasters\n"
        "assumption: speed matters | test: benchmark\n"
        "recommendation: optimize"
    )
    problem, assumptions, rec = parse_frame(reply)
    assert problem == "slow toasters"
    assert assumptions[0] == ("speed matters", "benchmark")
    assert rec == "optimize"


def test_parse_frame_extra_blank_and_prose_lines() -> None:
    """Extra blank and prose lines are ignored."""
    reply = (
        "Some intro text\n"
        "\n"
        "PROBLEM: slow\n"
        "ASSUMPTION: a | TEST: b\n"
        "Random note\n"
        "\n"
        "RECOMMENDATION: fix it"
    )
    problem, assumptions, rec = parse_frame(reply)
    assert problem == "slow"
    assert assumptions == [("a", "b")]
    assert rec == "fix it"


def test_parse_frame_pipe_in_test() -> None:
    """A line with '|' inside the test keeps the rest of the line as the test."""
    reply = "PROBLEM: test\nASSUMPTION: a | TEST: check | verify\nRECOMMENDATION: go"
    problem, assumptions, rec = parse_frame(reply)
    assert problem == "test"
    assert assumptions[0] == ("a", "check | verify")
    assert rec == "go"


def test_parse_frame_various_formats() -> None:
    """'ASSUMPTION: a|TEST: b' and 'assumption: a  |  test: b' both work."""
    reply1 = "PROBLEM: p\nASSUMPTION: a|TEST: b\nRECOMMENDATION: r"
    _p1, a1, _r1 = parse_frame(reply1)
    assert a1 == [("a", "b")]

    reply2 = "PROBLEM: p\nassumption: a  |  test: b\nRECOMMENDATION: r"
    _p2, a2, _r2 = parse_frame(reply2)
    assert a2 == [("a", "b")]


def test_parse_frame_first_only() -> None:
    """Only the first PROBLEM and first RECOMMENDATION count."""
    reply = (
        "PROBLEM: first\n"
        "PROBLEM: second\n"
        "ASSUMPTION: a | TEST: b\n"
        "RECOMMENDATION: first\n"
        "RECOMMENDATION: second"
    )
    problem, _assumptions, rec = parse_frame(reply)
    assert problem == "first"
    assert rec == "first"


def test_parse_frame_max_assumptions() -> None:
    """Seven assumption lines keep five."""
    lines = ["PROBLEM: p"]
    for i in range(7):
        lines.append(f"ASSUMPTION: a{i} | TEST: t{i}")
    lines.append("RECOMMENDATION: r")
    reply = "\n".join(lines)
    _, assumptions, _ = parse_frame(reply)
    assert len(assumptions) == 5


def test_parse_frame_no_problem_raises() -> None:
    """ValueError for no PROBLEM."""
    with pytest.raises(ValueError, match="no PROBLEM"):
        parse_frame("ASSUMPTION: a | TEST: b\nRECOMMENDATION: r")


def test_parse_frame_no_recommendation_raises() -> None:
    """ValueError for no RECOMMENDATION."""
    with pytest.raises(ValueError, match="no RECOMMENDATION"):
        parse_frame("PROBLEM: p\nASSUMPTION: a | TEST: b")


def test_parse_frame_no_assumption_raises() -> None:
    """ValueError for no assumption."""
    with pytest.raises(ValueError, match="no assumption"):
        parse_frame("PROBLEM: p\nRECOMMENDATION: r")


def test_parse_frame_assumption_no_test_raises() -> None:
    """ValueError for an assumption without '| TEST:'."""
    with pytest.raises(ValueError, match="no assumption"):
        parse_frame("PROBLEM: p\nASSUMPTION: no test here\nRECOMMENDATION: r")


def test_parse_frame_problem_blank_raises() -> None:
    """ValueError for 'PROBLEM:' with nothing after it."""
    with pytest.raises(ValueError, match="no PROBLEM"):
        parse_frame("PROBLEM: \nASSUMPTION: a | TEST: b\nRECOMMENDATION: r")


# -- note_text --


def test_note_text_front_matter() -> None:
    """note_text starts with the documented front matter."""
    session = _make_session()
    nt = note_text(session, "framed", FIXED_DT)
    assert nt.startswith("---\n")
    assert "type: idea" in nt
    assert f"id: {session.id}" in nt
    assert f"created: {FIXED_DT.isoformat()}" in nt


def test_note_text_title_from_idea() -> None:
    """Uses the first non-blank idea line cut to 80 characters as the '# ' title."""
    session = _make_session(idea="My Title\n\nbody")
    nt = note_text(session, "framed", FIXED_DT)
    assert "# My Title" in nt


def test_note_text_title_long_cut() -> None:
    """Title is cut to 80 characters."""
    long_title = "A" * 100
    session = _make_session(idea=long_title)
    nt = note_text(session, "framed", FIXED_DT)
    # Find the title line
    for line in nt.splitlines():
        if line.startswith("# "):
            assert len(line) == 82  # "# " + 80 chars
            break


def test_note_text_ends_with_framed_newline() -> None:
    """Ends with framed (one trailing newline)."""
    session = _make_session()
    framed = "framed body\n"
    nt = note_text(session, framed, FIXED_DT)
    assert nt.endswith("framed body\n")
    # Exactly one trailing newline
    assert not nt.endswith("\n\n")
