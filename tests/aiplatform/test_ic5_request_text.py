"""Tests for request_text in aiplatform.jobs.idea_chat."""

import pytest

from aiplatform.jobs.idea_chat import request_text


def test_basic_output() -> None:
    """The basic case produces the expected output."""
    result = request_text("## Problem\nX\n", "plant-log-1")
    assert result == "# Request from idea plant-log-1\n\n## Problem\nX\n"


def test_surrounding_blank_lines_stripped() -> None:
    """Surrounding blank lines in framed are stripped.

    The result ends with exactly one newline.
    """
    framed = "\n\n## Problem\nX\n\n"
    result = request_text(framed, "plant-log-1")
    assert result == "# Request from idea plant-log-1\n\n## Problem\nX\n"
    assert result.endswith("\n")
    assert not result.endswith("\n\n")


def test_blank_framed_raises_value_error() -> None:
    """A blank or whitespace-only framed raises ValueError."""
    for blank in ["", "  ", "\n", "\n\n", "   \n  "]:
        with pytest.raises(ValueError):
            request_text(blank, "plant-log-1")


@pytest.mark.parametrize(
    "idea_id",
    [
        "Plant",
        "-x",
        "a/b",
        "a b",
        "a\n",
        "a" + "-" * 64,  # 65 characters
    ],
)
def test_invalid_idea_ids_raise_value_error(idea_id: str) -> None:
    """Invalid idea ids raise ValueError."""
    with pytest.raises(ValueError) as exc_info:
        request_text("## Problem\nX\n", idea_id)
    error_msg = str(exc_info.value)
    assert idea_id not in error_msg


def test_empty_idea_id_raises_value_error() -> None:
    """Empty idea id raises ValueError."""
    with pytest.raises(ValueError) as exc_info:
        request_text("## Problem\nX\n", "")
    error_msg = str(exc_info.value)
    assert error_msg != ""


@pytest.mark.parametrize(
    "idea_id",
    [
        "a",
        "0x",
        "a" + "-" * 63,  # 64 characters
    ],
)
def test_valid_idea_ids_accepted(idea_id: str) -> None:
    """Valid idea ids are accepted."""
    result = request_text("## Problem\nX\n", idea_id)
    assert result.startswith(f"# Request from idea {idea_id}\n\n")
