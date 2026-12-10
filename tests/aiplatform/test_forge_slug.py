"""Tests for valid_slug in forge module."""

from hypothesis import given
from hypothesis import strategies as st

from aiplatform.development.forge import SLUG, valid_slug


def test_valid_slug_accepts_abc() -> None:
    """Three lowercase letters is a valid slug."""
    assert valid_slug("abc") is True


def test_valid_slug_rejects_too_short() -> None:
    """Two characters is too short for a valid slug."""
    assert valid_slug("ab") is False


def test_valid_slug_accepts_32_chars() -> None:
    """A 32-character slug matching the pattern is valid."""
    assert valid_slug("a" + "b" * 31) is True


def test_valid_slug_rejects_33_chars() -> None:
    """A 33-character slug exceeds the maximum length."""
    assert valid_slug("a" + "b" * 32) is False


def test_valid_slug_rejects_invalid_patterns() -> None:
    """Slugs with invalid chars, double-dash, or trailing dash are refused."""
    assert valid_slug("1abc") is False
    assert valid_slug("Abc") is False
    assert valid_slug("ab_c") is False
    assert valid_slug("ab--c") is False
    assert valid_slug("abc-") is False


def test_valid_slug_rejects_retired() -> None:
    """A slug in the retired set is refused."""
    retired = frozenset({"abc"})
    assert valid_slug("abc", retired=retired) is False


@given(st.text(alphabet="ab-1Z_", max_size=40))
def test_valid_slug_implies_slug_match_and_no_double_dash(t: str) -> None:
    """If valid_slug returns True then SLUG matches and no double-dash."""
    if valid_slug(t):
        assert SLUG.fullmatch(t) is not None
        assert "--" not in t
