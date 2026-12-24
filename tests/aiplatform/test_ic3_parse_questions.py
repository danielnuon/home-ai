"""The planner's numbered questions are read from its reply, and nothing else is."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.jobs.idea_chat import MAX_QUESTIONS, parse_questions

LINE = (
    st.text(st.characters(exclude_categories=["Cc", "Cs", "Zl", "Zp"]), min_size=1, max_size=40)
    .map(str.strip)
    .filter(bool)
)


def test_dot_and_bracket_numbers() -> None:
    """Both ways of numbering are read, without the number."""
    assert parse_questions("1. Who uses it?\n2) How often?") == ["Who uses it?", "How often?"]


def test_spaces_and_prose_are_ignored() -> None:
    """Blank space around a question goes, and lines without a number are skipped."""
    reply = "Sure, 2 things:\n\n  1.   Who uses it?  \r\n\t2) How  often?\nThat is all."
    assert parse_questions(reply) == ["Who uses it?", "How  often?"]


def test_only_the_first_questions_count() -> None:
    """More than the limit are cut, keeping the order."""
    reply = "\n".join(f"{n}. Q{n}" for n in range(1, 6))
    assert parse_questions(reply) == ["Q1", "Q2", "Q3"]
    assert MAX_QUESTIONS == 3


def test_a_number_inside_a_question_stays() -> None:
    """Only the leading number is removed, also one of two digits."""
    assert parse_questions("12. Is 1. or 2) better?") == ["Is 1. or 2) better?"]


@pytest.mark.parametrize(
    "reply", ["", "No questions.", "1.no space", "1. ", "1.\nWho uses it?", "- 1. Who?", "1 Who?"]
)
def test_no_question_is_an_error(reply: str) -> None:
    """A reply without a numbered question is refused; a number never takes the next line."""
    with pytest.raises(ValueError, match="no numbered question"):
        parse_questions(reply)


@settings(max_examples=200)
@given(st.lists(LINE, min_size=1, max_size=6))
def test_numbered_lines_come_back(texts: list[str]) -> None:
    """Any one-line texts written as a numbered list are read back."""
    reply = "\n".join(f"{n}. {text}" for n, text in enumerate(texts, 1))
    assert parse_questions(reply) == texts[:MAX_QUESTIONS]
