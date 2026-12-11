"""Tests for valid_slug in forge module."""

from aiplatform.development.forge import valid_slug


def test_valid_slug_short() -> None:
    """Short valid slug 'abc' is accepted."""
    assert valid_slug("abc") is True


def test_valid_slug_length_bounds() -> None:
    """A 32-character valid slug is accepted but 33 is too long."""
    assert valid_slug("a" + "b" * 31) is True
    assert valid_slug("a" + "b" * 32) is False


def test_valid_slug_too_short() -> None:
    """Slug 'ab' is too short and is refused."""
    assert valid_slug("ab") is False


def test_valid_slug_invalid_chars_and_format() -> None:
    """Slugs with invalid chars or format are refused."""
    assert valid_slug("1abc") is False
    assert valid_slug("Abc") is False
    assert valid_slug("ab_c") is False
    assert valid_slug("ab--c") is False
    assert valid_slug("abc-") is False


def test_valid_slug_retired() -> None:
    """A retired slug is refused."""
    assert valid_slug("abc", retired=frozenset({"abc"})) is False
