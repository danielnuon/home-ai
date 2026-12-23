"""Tests for the short-pattern error message in scripts/local-coder/heal.py."""

import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))  # integrator imports its siblings by name

import heal  # noqa: E402


def test_short_pattern_message_contains_line_and_length() -> None:
    r"""# c\n\nab\n" raises ValueError with "line 3" and "(2)".

    Line 1 is a comment (skipped), line 2 is blank (skipped),
    line 3 is "ab" which is 2 characters.
    """
    with pytest.raises(ValueError) as exc_info:
        heal.load_infra_patterns("# c\n\nab\n")
    msg = str(exc_info.value)
    assert "line 3" in msg
    assert "(2)" in msg


def test_single_char_pattern_message() -> None:
    r"""x\n" raises with "line 1" and "(1)".

    Line 1 is "x" which is 1 character.
    """
    with pytest.raises(ValueError) as exc_info:
        heal.load_infra_patterns("x\n")
    msg = str(exc_info.value)
    assert "line 1" in msg
    assert "(1)" in msg


def test_three_char_pattern_message() -> None:
    r"""abc\n" raises with "(3)".

    Line 1 is "abc" which is 3 characters.
    """
    with pytest.raises(ValueError) as exc_info:
        heal.load_infra_patterns("abc\n")
    msg = str(exc_info.value)
    assert "(3)" in msg


def test_padded_pattern_loads() -> None:
    r"""Padded pattern "  timeout  \n" loads as ["timeout"].

    After stripping, "timeout" is 7 characters which is >= 4, so it loads.
    """
    result = heal.load_infra_patterns("  timeout  \n")
    assert result == ["timeout"]


def test_message_does_not_contain_pattern_text() -> None:
    """The message for a 2-char pattern does not contain the pattern text itself.

    The error message should report the length but not the pattern text itself.
    """
    with pytest.raises(ValueError) as exc_info:
        heal.load_infra_patterns("zq\n")
    msg = str(exc_info.value)
    assert "zq" not in msg
