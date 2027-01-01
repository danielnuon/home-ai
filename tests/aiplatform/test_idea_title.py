"""Tests for idea_title."""

from aiplatform.jobs.idea_sessions import idea_title


def test_empty_string():
    """Empty string gives empty string."""
    assert idea_title("") == ""


def test_only_spaces():
    """Only spaces gives empty string."""
    assert idea_title("  \n\t\n") == ""


def test_first_non_blank_line():
    """First non-blank line stripped and returned."""
    assert idea_title("\n  Plants  \nmore") == "Plants"


def test_long_line_cut_to_80():
    """81 chars line cut to 80 chars."""
    assert idea_title("x" * 81) == "x" * 80
