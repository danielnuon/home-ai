"""Tests for prompt_budget.excerpt — pure 1-based line slicing."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
prompt_budget = importlib.import_module("prompt_budget")
excerpt = prompt_budget.excerpt


# --- happy-path slices ---


def test_single_line_no_trailing_lf() -> None:
    """One line without trailing LF returns the line as-is."""
    assert excerpt("hello", 1, 1) == "hello"


def test_single_line_with_trailing_lf() -> None:
    """One line with trailing LF preserves it."""
    assert excerpt("hello\n", 1, 1) == "hello\n"


def test_first_and_last_basic() -> None:
    """Basic inclusive range on a multi-line string."""
    text = "a\nb\nc\n"
    assert excerpt(text, 1, 2) == "a\nb\n"
    assert excerpt(text, 2, 3) == "b\nc\n"
    assert excerpt(text, 1, 3) == "a\nb\nc\n"


def test_blank_lines() -> None:
    """Blank lines are preserved in the slice."""
    text = "a\n\nb\n"
    assert excerpt(text, 1, 3) == "a\n\nb\n"
    assert excerpt(text, 2, 2) == "\n"
    assert excerpt(text, 2, 3) == "\nb\n"


def test_exact_crlf_without_losing_crs() -> None:
    """CRLF line endings are preserved exactly."""
    text = "a\r\nb\r\nc\r\n"
    assert excerpt(text, 1, 3) == "a\r\nb\r\nc\r\n"
    assert excerpt(text, 1, 2) == "a\r\nb\r\n"
    assert excerpt(text, 2, 3) == "b\r\nc\r\n"


def test_missing_final_newline() -> None:
    """A string without trailing LF is handled correctly."""
    text = "a\nb\nc"
    assert excerpt(text, 1, 3) == "a\nb\nc"
    assert excerpt(text, 1, 2) == "a\nb\n"
    assert excerpt(text, 2, 3) == "b\nc"


def test_form_feed_in_line() -> None:
    """Form feed characters belong to the line, not boundaries."""
    text = "a\x0cb\n"
    assert excerpt(text, 1, 1) == "a\x0cb\n"


def test_bare_cr_and_u2028_in_line() -> None:
    """Bare CR and U+2028 are not line boundaries."""
    text = "a\rb\u2028c\n"
    assert excerpt(text, 1, 1) == "a\rb\u2028c\n"


def test_last_exceeds_lines_clips_at_eof() -> None:
    """When last exceeds available lines, clip at EOF."""
    text = "a\nb\n"
    assert excerpt(text, 1, 10**40) == "a\nb\n"
    assert excerpt(text, 2, 10**40) == "b\n"


# --- error cases ---


def test_empty_source() -> None:
    """Empty string raises ValueError."""
    with pytest.raises(ValueError, match="empty"):
        excerpt("", 1, 1)


def test_bool_first_index() -> None:
    """Bool for first is rejected."""
    with pytest.raises(ValueError, match="first"):
        excerpt("a\n", True, 1)


def test_bool_last_index() -> None:
    """Bool for last is rejected."""
    with pytest.raises(ValueError, match="last"):
        excerpt("a\n", 1, False)


def test_zero_first() -> None:
    """first=0 raises ValueError."""
    with pytest.raises(ValueError, match=">= 1"):
        excerpt("a\n", 0, 1)


def test_reversed_range() -> None:
    """Last < first raises ValueError."""
    with pytest.raises(ValueError, match=">= first"):
        excerpt("a\nb\n", 2, 1)


def test_missing_first_line() -> None:
    """First beyond line count raises ValueError."""
    with pytest.raises(ValueError, match="does not exist"):
        excerpt("a\nb\n", 3, 5)


def test_non_string_text() -> None:
    """Non-string text raises ValueError."""
    with pytest.raises(ValueError, match="string"):
        excerpt(123, 1, 1)


def test_non_int_first() -> None:
    """Non-int first raises ValueError."""
    with pytest.raises(ValueError, match="first"):
        excerpt("a\n", "1", 1)


def test_non_int_last() -> None:
    """Non-int last raises ValueError."""
    with pytest.raises(ValueError, match="last"):
        excerpt("a\n", 1, "1")
