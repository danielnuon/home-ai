"""Tests for SessionIdeas.answer return value (spec v2 §14, answer result).

The return of SessionIdeas.answer can be mutated to None undetected.
"""

from pathlib import Path

from tests.control_center.test_ia1_session_ideas import _make_ideas, _make_sessions


def test_answer_returns_correct_idea_view(tmp_path: Path) -> None:
    """After start and one answer the returned IdeaView has correct fields."""
    ask_replies = [
        "1. Who is it for?\n2. What does done look like?",
        "1. How will you measure success?\n2. What is the scope?",
    ]
    sessions, _ = _make_sessions(
        tmp_path,
        ask_replies=ask_replies,
    )
    ideas = _make_ideas(sessions)
    start_view = ideas.start("My idea")
    answer_view = ideas.answer(start_view.id, "My answer")

    # Same id and initial idea
    assert answer_view.id == start_view.id
    assert answer_view.idea == "My idea"
    # State is asking
    assert answer_view.state == "asking"
    # One round left (3 - 2 planner turns = 1)
    assert answer_view.rounds_left == 1
    # Exact turn sequence: planner, owner, planner
    assert len(answer_view.turns) == 3
    assert answer_view.turns[0].role == "planner"
    assert answer_view.turns[0].text == "1. Who is it for?\n2. What does done look like?"
    assert answer_view.turns[1].role == "owner"
    assert answer_view.turns[1].text == "My answer"
    assert answer_view.turns[2].role == "planner"
    assert answer_view.turns[2].text == "1. How will you measure success?\n2. What is the scope?"
    # No framed, note, or request
    assert answer_view.framed == ""
    assert answer_view.note_rel == ""
    assert answer_view.request_rel == ""

    # Compare to get on the same id
    get_view = ideas.get(answer_view.id)
    assert get_view.id == answer_view.id
    assert get_view.idea == answer_view.idea
    assert get_view.state == answer_view.state
    assert get_view.rounds_left == answer_view.rounds_left
    assert len(get_view.turns) == len(answer_view.turns)
    for i in range(len(answer_view.turns)):
        assert get_view.turns[i].role == answer_view.turns[i].role
        assert get_view.turns[i].text == answer_view.turns[i].text
    assert get_view.framed == answer_view.framed
    assert get_view.note_rel == answer_view.note_rel
    assert get_view.request_rel == answer_view.request_rel
