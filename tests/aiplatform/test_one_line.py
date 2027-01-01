"""Tests for one_line."""

from aiplatform.personal.payees import one_line


def test_newline_between_words():
    """Test that newline between words is replaced with a space."""
    assert one_line("A\nB") == "A B"


def test_spaces_around_words():
    """Test that extra spaces are collapsed."""
    assert one_line("  a   b ") == "a b"


def test_empty_string():
    """Test that empty string returns Unnamed."""
    assert one_line("") == "Unnamed"


def test_invisible_characters_only():
    """Test that invisible characters only returns Unnamed."""
    assert one_line("\u200b\u202e") == "Unnamed"


def test_accented_character():
    """Test that accented characters are kept as-is."""
    assert one_line("Caf\u00e9") == "Caf\u00e9"
