"""Fault tests for aiplatform.pipeline_engine.turn_note."""

import calendar
from datetime import UTC, datetime
from unittest.mock import patch

from aiplatform.pipeline_engine.turn_note import chosen, turn_note


def test_exact_text_without_notes() -> None:
    """The exact text without notes, with ] on the same line."""
    now = datetime(2027, 1, 1, 0, 5, tzinfo=UTC)
    result = turn_note(now, [])
    expected = "[From Brain, not typed by the Owner. It is Friday, 1 January 2027, 00:05.]"
    assert result == expected


def test_exact_text_with_one_note() -> None:
    """The exact text with one note."""
    now = datetime(2027, 1, 1, 0, 5, tzinfo=UTC)
    result = turn_note(now, ["hello"])
    expected = (
        "[From Brain, not typed by the Owner. It is Friday, 1 January 2027, 00:05."
        "\nThe Owner asked you to remember:\n- hello]"
    )
    assert result == expected


def test_turn_note_various_line_breaks() -> None:
    """turn_note with notes containing various line breaks."""
    now = datetime(2027, 1, 1, 0, 5, tzinfo=UTC)

    notes = ["a\nb]", "a\r\nb", "a\u2028b", "a\x85b"]
    result = turn_note(now, notes)

    lines = result.splitlines()
    assert len(lines) == 6

    assert result.count("]") == 1
    assert result.endswith("]")


def test_chosen_muller() -> None:
    """The question 'Müller?' finds 'call müller back'."""
    items = [
        {"text": "call müller back", "status": "active", "pinned": 0},
    ]
    result = chosen(items, "Müller?")
    assert result == ["call müller back"]


def test_chosen_strasse() -> None:
    """The question 'STRASSE' finds 'the straße is closed'."""
    items = [
        {"text": "the straße is closed", "status": "active", "pinned": 0},
    ]
    result = chosen(items, "STRASSE")
    assert result == ["the straße is closed"]


def test_weekday_with_monkeypatch() -> None:
    """With calendar.day_name replaced by monkeypatch, weekday is still English."""
    with patch.object(
        calendar, "day_name", ("Xday", "Yday", "Zday", "Wday", "Vday", "Uday", "Tday")
    ):
        now = datetime(2027, 1, 1, 0, 5, tzinfo=UTC)
        result = turn_note(now, [])
        assert "Friday" in result
        assert "Xday" not in result
