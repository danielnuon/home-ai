"""Tests for parse_note (spec v2 §7.2)."""

from datetime import date, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import Note, NoteError, parse_note


def _make_note(**fields) -> str:
    """Build a note text with the given front-matter fields."""
    lines = ["---"]
    for k, v in fields.items():
        lines.append(f"{k}: {v}")
    lines.append("---")
    return "\n".join(lines)


# 1. Full project note
def test_full_project_note() -> None:
    """A full project note with all ten keys, a # Roof heading, one task."""
    text = (
        "---\n"
        "type: project\n"
        "area: home-yard\n"
        "status: active\n"
        "due: 2026-12-20\n"
        "lead_days: 14\n"
        "priority: 1\n"
        "updated: 2026-12-17T10:00\n"
        "asset: honda-crv\n"
        "next_action: Call the roofer\n"
        "repeat: weekly\n"
        "---\n"
        "# Roof\n"
        "- [ ] Inspect the roof\n"
        "body text\n"
    )
    note = parse_note(text, rel="projects/roof.md", cls=DataClass.INTERNAL)
    assert note.rel == "projects/roof.md"
    assert note.cls == DataClass.INTERNAL
    assert note.type == "project"
    assert note.title == "Roof"
    assert note.area == "home-yard"
    assert note.status == "active"
    assert note.due == date(2026, 12, 20)
    assert note.updated == datetime(2026, 12, 17, 10, 0)
    assert note.lead_days == 14
    assert note.priority == 1
    assert note.asset == "honda-crv"
    assert note.next_action == "Call the roofer"
    assert note.repeat == "weekly"
    assert len(note.tasks) == 1
    assert note.tasks[0].text == "Inspect the roof"
    assert note.tasks[0].done is False


# 2. No front matter
def test_no_front_matter() -> None:
    """No front matter: type 'note', title from file name, all optional fields None."""
    text = "# Hello\nJust a note.\n"
    note = parse_note(text, rel="notes/hello.md", cls=DataClass.PUBLIC)
    assert note.type == "note"
    assert note.title == "Hello"
    assert note.area is None
    assert note.status is None
    assert note.due is None
    assert note.updated is None
    assert note.lead_days is None
    assert note.priority is None
    assert note.asset is None
    assert note.next_action is None
    assert note.repeat is None


# 3. Title falls back to file name when heading is "# " only
def test_title_fallback_on_empty_heading() -> None:
    """When the heading is '# ' only (empty after # ), title falls back to file name."""
    text = "---\ntype: note\n---\n# \nbody\n"
    note = parse_note(text, rel="notes/empty-title.md", cls=DataClass.PUBLIC)
    assert note.title == "empty-title"


# 4. Bad values raise NoteError (parametrized)
@pytest.mark.parametrize(
    "field,value",
    [
        ("type", "bogus"),
        ("status", "open"),
        ("due", "2026-13-01"),
        ("due", "2026-12-1"),
        ("due", "20261220"),
        ("updated", "2026-12-17"),
        ("updated", "2026-12-17T10:00+00:00"),
        ("lead_days", "-1"),
        ("lead_days", "367"),
        ("lead_days", "+1"),
        ("priority", "4"),
        ("priority", "0"),
        ("area", "Home"),
        ("area", "-x"),
        ("asset", "a b"),
    ],
)
def test_bad_value_raises(field: str, value: str) -> None:
    """Each bad value raises NoteError."""
    text = f"---\n{field}: {value}\n---\n# Title\nbody\n"
    with pytest.raises(NoteError):
        parse_note(text, rel="test.md", cls=DataClass.PUBLIC)


# 5. lead_days 0 and 366 kept; priority 3 kept
def test_valid_lead_days_and_priority() -> None:
    """lead_days 0 and 366 are kept; priority 3 is kept."""
    text = "---\nlead_days: 0\n---\n# T\n"
    note = parse_note(text, rel="t.md", cls=DataClass.PUBLIC)
    assert note.lead_days == 0

    text2 = "---\nlead_days: 366\n---\n# T\n"
    note2 = parse_note(text2, rel="t.md", cls=DataClass.PUBLIC)
    assert note2.lead_days == 366

    text3 = "---\npriority: 3\n---\n# T\n"
    note3 = parse_note(text3, rel="t.md", cls=DataClass.PUBLIC)
    assert note3.priority == 3


# 6. updated with seconds
def test_updated_with_seconds() -> None:
    """updated: 2026-12-17T10:00:05 keeps the seconds."""
    text = "---\nupdated: 2026-12-17T10:00:05\n---\n# T\n"
    note = parse_note(text, rel="t.md", cls=DataClass.PUBLIC)
    assert note.updated == datetime(2026, 12, 17, 10, 0, 5)


# 7. Text over MAX_NOTE_BYTES raises
def test_text_too_large() -> None:
    """Text over MAX_NOTE_BYTES raises NoteError."""
    big = "x" * (1_000_001)
    with pytest.raises(NoteError):
        parse_note(big, rel="big.md", cls=DataClass.PUBLIC)


# 8. Error message never contains the bad value
def test_error_message_no_value() -> None:
    """The error message never contains the bad value."""
    text = "---\narea: SECRETVALUE\n---\n# T\n"
    with pytest.raises(NoteError) as exc_info:
        parse_note(text, rel="t.md", cls=DataClass.PUBLIC)
    assert "SECRETVALUE" not in str(exc_info.value)


# 9. Hypothesis test
@given(st.text(max_size=300))
def test_hypothesis_parse_note(s: str) -> None:
    """Random text either returns a Note or raises NoteError, nothing else."""
    text = f"---\n{s}\n---\nbody"
    try:
        result = parse_note(text, rel="t.md", cls=DataClass.PUBLIC)
        assert isinstance(result, Note)
    except NoteError:
        return
