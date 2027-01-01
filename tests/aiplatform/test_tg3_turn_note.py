"""Tests for aiplatform.pipeline_engine.turn_note helpers."""

from datetime import UTC, datetime

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.pipeline_engine.turn_note import CHARS_MAX, NOTES_MAX, chosen, turn_note

# ── turn_note output format ────────────────────────────────────────────────


def test_turn_note_with_notes_format() -> None:
    """Both shapes above, exactly; 00:05 shows as 00:05."""
    now = datetime(2026, 12, 31, 15, 48, tzinfo=UTC)
    result = turn_note(now, ["first note", "second note"])
    expected = (
        "[From Brain, not typed by the Owner. "
        "It is Thursday, 31 December 2026, 15:48.\n"
        "The Owner asked you to remember:\n"
        "- first note\n"
        "- second note]"
    )
    assert result == expected


def test_turn_note_without_notes_format() -> None:
    """Without notes it is the first line alone, closed with ]."""
    now = datetime(2027, 1, 1, 0, 5, tzinfo=UTC)
    result = turn_note(now, [])
    expected = "[From Brain, not typed by the Owner. It is Friday, 1 January 2027, 00:05.]"
    assert result == expected


def test_turn_note_day_1_format() -> None:
    """Day 1 as 1 January 2027."""
    now = datetime(2027, 1, 1, 0, 0, tzinfo=UTC)
    result = turn_note(now, [])
    assert "1 January 2027" in result


# ── naive now refused ──────────────────────────────────────────────────────


def test_naive_now_refused() -> None:
    """A naive now is refused."""
    now = datetime(2026, 12, 31, 15, 48)
    with pytest.raises(ValueError, match="timezone"):
        turn_note(now, [])


# ── chosen: pinned first ──────────────────────────────────────────────────


def test_pinned_first() -> None:
    """Pinned items come first in the result."""
    items = [
        {"text": "unpinned A here", "status": "active", "pinned": 0},
        {"text": "pinned B here", "status": "active", "pinned": 1},
        {"text": "unpinned C here", "status": "active", "pinned": 0},
    ]
    result = chosen(items, "here")
    assert result[0] == "pinned B here"
    assert len(result) == 3


# ── chosen: proposed and superseded never included ─────────────────────────


def test_proposed_and_superseded_excluded() -> None:
    """A proposed and a superseded item never included, also when pinned."""
    items = [
        {"text": "superseded content", "status": "superseded", "pinned": 0},
        {"text": "proposed content", "status": "proposed", "pinned": 0},
        {"text": "superseded pinned", "status": "superseded", "pinned": 1},
        {"text": "proposed pinned", "status": "proposed", "pinned": 1},
        {"text": "active one here", "status": "active", "pinned": 0},
    ]
    result = chosen(items, "here")
    assert result == ["active one here"]


# ── chosen: case-insensitive word match ────────────────────────────────────


def test_case_insensitive_match() -> None:
    """A match ignores case: Dentist? finds dentist."""
    items = [
        {"text": "See dentist tomorrow", "status": "active", "pinned": 0},
    ]
    result = chosen(items, "Dentist?")
    assert result == ["See dentist tomorrow"]


# ── chosen: short words don't match ────────────────────────────────────────


def test_short_words_no_match() -> None:
    """the matches nothing because it is under 4 characters."""
    items = [
        {"text": "the quick brown fox", "status": "active", "pinned": 0},
    ]
    result = chosen(items, "the")
    assert result == []


# ── chosen: nine pinned give eight ────────────────────────────────────────


def test_nine_pinned_give_eight() -> None:
    """Nine pinned give eight (NOTES_MAX)."""
    items = [{"text": f"pinned item {i}", "status": "active", "pinned": 1} for i in range(9)]
    result = chosen(items, "anything")
    assert len(result) == NOTES_MAX


# ── chosen: CHARS_MAX boundary ────────────────────────────────────────────


def test_chars_max_exact_fit() -> None:
    """Texts that together are exactly CHARS_MAX all stay."""
    text = "a" * CHARS_MAX
    items = [
        {"text": text, "status": "active", "pinned": 1},
    ]
    result = chosen(items, "anything")
    assert len(result) == 1


def test_chars_max_one_over() -> None:
    """One character more drops the last."""
    text = "a" * (CHARS_MAX + 1)
    items = [
        {"text": text, "status": "active", "pinned": 1},
    ]
    result = chosen(items, "anything")
    assert result == []


def test_chars_max_boundary_with_multiple() -> None:
    """Multiple texts: exactly CHARS_MAX all stay, one more drops last."""
    text1 = "a" * 100
    text2 = "a" * (CHARS_MAX - 100)
    text3 = "a" * 10
    items = [
        {"text": text1, "status": "active", "pinned": 1},
        {"text": text2, "status": "active", "pinned": 1},
        {"text": text3, "status": "active", "pinned": 1},
    ]
    result = chosen(items, "anything")
    assert len(result) == 2
    assert result[0] == text1
    assert result[1] == text2


# ── chosen: line breaks become spaces ──────────────────────────────────────


def test_line_breaks_become_spaces() -> None:
    """Line breaks in a text become spaces."""
    items = [
        {"text": "line one\nline two", "status": "active", "pinned": 0},
    ]
    result = chosen(items, "line")
    assert result == ["line one line two"]


# ── note escaping: [ and ] become ( and ) ─────────────────────────────────


def test_note_bracket_escaping() -> None:
    """A note with a line break and ] stays one line, and the block has
    exactly one ], at its end.
    """
    now = datetime(2026, 12, 31, 15, 48, tzinfo=UTC)
    note = "remember [this]\nand that"
    result = turn_note(now, [note])
    # The ] in the note should become (
    assert "(" in result
    assert result.count("]") == 1
    # The ] should be at the very end
    assert result.endswith("]")


# ── hypothesis: weekday matches calendar ───────────────────────────────────


def _make_aware(dt: datetime) -> datetime:
    """Make a naive datetime timezone-aware."""
    return dt.replace(tzinfo=UTC)


@given(
    st.integers(min_value=2000, max_value=2100),
    st.integers(min_value=1, max_value=12),
    st.integers(min_value=1, max_value=31),
)
@settings(max_examples=1000)
def test_weekday_matches_calendar(year: int, month: int, day: int) -> None:
    """Dates from 2000 to 2100: the weekday equals
    a fixed English tuple of day names.
    """
    try:
        now = _make_aware(datetime(year, month, day, 12, 0))
    except ValueError:
        return  # skip invalid dates
    result = turn_note(now, [])
    DAYS = (
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    )
    expected_weekday = DAYS[now.weekday()]
    assert expected_weekday in result
