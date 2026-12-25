"""Tests for speech_text.paragraphs."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.voice.speech_text import paragraphs

_test_data = [
    ("- one\n- two", ["one", "two"]),
    ("1. First\n2) Second", ["First", "Second"]),
    ("  - nested item", ["nested item"]),
    ("# T\ntext\nmore", ["T", "text more"]),
    ("a\n\n---\nb", ["a", "b"]),
    ("> q1\n> q2", ["q1 q2"]),
    ("> - a\n> - b", ["a", "b"]),
    ("**b** and *i* and _i_ and `c()`", ["b and i and i and c()"]),
    ("***both***", ["both"]),
    ("snake_case_name and 2 * 3 * 4", ["snake_case_name and 2 * 3 * 4"]),
    ("See https://e.com/x. Now", ["See a link. Now"]),
    ("(https://e.com)", ["(a link)"]),
    ("![pic](http://x/y.png) [w](http://a)", ["pic w"]),
    ("```\ncode", ["Code is on screen."]),
    ("```\n```", ["Code is on screen."]),
    ("before\n```py\nx\n```\nafter", ["before", "Code is on screen.", "after"]),
    ("|a|b|\n|-|-|\n|1|2|\nend", ["A table is on screen.", "end"]),
    ("| one line", ["| one line"]),
    ("a\x00b\tc\u202e", ["a b c"]),
    ("", []),
    ("- do\n ```py\n x\n ```\nafter", ["do", "Code is on screen.", "after"]),
    (" |a|\n |b|\nend", ["A table is on screen.", "end"]),
]


@pytest.mark.parametrize(("input_text", "expected"), _test_data)
def test_paragraphs(input_text: str, expected: list[str]) -> None:
    """Verify exact output for known inputs."""
    assert paragraphs(input_text) == expected


@settings(max_examples=150)
@given(text=st.text(max_size=2000))
def test_paragraphs_hypothesis(text: str) -> None:
    """No result is blank and none holds a newline."""
    result = paragraphs(text)
    for part in result:
        assert part.strip() != "", "result must not be blank"
        assert "\n" not in part, "result must not hold a newline"
