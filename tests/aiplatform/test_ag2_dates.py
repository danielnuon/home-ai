"""Tests for check_values date validation and note.edit field combinations."""

from datetime import date
from itertools import combinations

import pytest

from aiplatform.aivault.suggested_edits import EditError, check_values

# Deterministic reference dates: years 1900/2000/2100/2400, leap days, Jan 01, Feb 28, Dec 31
_VALID_DATES: list[str] = [
    date(1900, 1, 1).isoformat(),
    date(1900, 2, 28).isoformat(),
    date(1900, 12, 31).isoformat(),
    date(2000, 1, 1).isoformat(),
    date(2000, 2, 29).isoformat(),
    date(2000, 12, 31).isoformat(),
    date(2100, 1, 1).isoformat(),
    date(2100, 2, 28).isoformat(),
    date(2100, 12, 31).isoformat(),
    date(2400, 1, 1).isoformat(),
    date(2400, 2, 29).isoformat(),
    date(2400, 12, 31).isoformat(),
]

_AREAS: list[str] = ["home", "work"]


def _valid_note_edit_values() -> dict[str, str]:
    """Return a minimal valid note.edit payload."""
    return {"status": "active", "due": _VALID_DATES[0], "next_action": "Do it", "add": "notes"}


def _all_nonempty_subsets(fields: tuple[str, ...]) -> list[list[str]]:
    """All nonempty subsets of *fields* as lists."""
    result: list[list[str]] = []
    for size in range(1, len(fields) + 1):
        for combo in combinations(fields, size):
            result.append(list(combo))
    return result


class TestDateValidation:
    """Date validation: valid dates pass, invalid dates raise EditError."""

    def test_valid_dates_pass(self) -> None:
        """Every reference date is accepted for note.edit due."""
        for d in _VALID_DATES:
            values = {"status": "active", "due": d}
            result = check_values("note.edit", values, _AREAS)
            assert result == values

    def test_invalid_month_raises(self) -> None:
        """Month 00 raises EditError."""
        values = {"status": "active", "due": "2000-00-15"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_invalid_month_13_raises(self) -> None:
        """Month 13 raises EditError."""
        values = {"status": "active", "due": "2000-13-01"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_invalid_day_32_raises(self) -> None:
        """Day 32 raises EditError."""
        values = {"status": "active", "due": "2000-01-32"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_invalid_day_00_raises(self) -> None:
        """Day 00 raises EditError."""
        values = {"status": "active", "due": "2000-01-00"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_feb_29_leap_year_2000_passes(self) -> None:
        """February 29 in leap year 2000 is valid."""
        values = {"status": "active", "due": "2000-02-29"}
        result = check_values("note.edit", values, _AREAS)
        assert result == values

    def test_feb_29_non_leap_year_2100_raises(self) -> None:
        """February 29 in non-leap year 2100 raises EditError."""
        values = {"status": "active", "due": "2100-02-29"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_feb_29_non_leap_year_1900_raises(self) -> None:
        """February 29 in non-leap year 1900 raises EditError."""
        values = {"status": "active", "due": "1900-02-29"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_year_0000_raises(self) -> None:
        """Year 0000 raises EditError."""
        values = {"status": "active", "due": "0000-01-01"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_full_time_format_raises(self) -> None:
        """A full time like 2000-01-01T12:00:00 raises EditError."""
        values = {"status": "active", "due": "2000-01-01T12:00:00"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_non_zero_padded_date_raises(self) -> None:
        """A non-zero-padded date like 2000-1-1 raises EditError."""
        values = {"status": "active", "due": "2000-1-1"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_iso_week_date_raises(self) -> None:
        """An ISO week date like 2000-W01-1 raises EditError."""
        values = {"status": "active", "due": "2000-W01-1"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_compact_date_raises(self) -> None:
        """A compact date like 20000101 raises EditError."""
        values = {"status": "active", "due": "20000101"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_non_ascii_digits_raises(self) -> None:
        """Non-ASCII digits like ２０００-０１-０１ raise EditError."""
        values = {"status": "active", "due": "２０００-０１-０１"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)

    def test_suffix_on_date_raises(self) -> None:
        """A date with a suffix like 2000-01-01x raises EditError."""
        values = {"status": "active", "due": "2000-01-01x"}
        with pytest.raises(EditError):
            check_values("note.edit", values, _AREAS)


class TestNoteEditFieldCombinations:
    """All nonempty subsets of note.edit optional fields with valid values."""

    _EDIT_FIELDS: tuple[str, ...] = ("status", "due", "next_action", "add")

    def test_all_nonempty_subsets_pass(self) -> None:
        """Every nonempty subset of note.edit fields produces a result equal to input."""
        subsets = _all_nonempty_subsets(self._EDIT_FIELDS)
        for subset in subsets:
            values: dict[str, str] = {}
            for field in subset:
                if field == "status":
                    values[field] = "active"
                elif field == "due":
                    values[field] = _VALID_DATES[0]
                elif field == "next_action":
                    values[field] = "Do it"
                elif field == "add":
                    values[field] = "notes"
            result = check_values("note.edit", values, _AREAS)
            assert result == values

    def test_empty_values_raises(self) -> None:
        """Empty dict raises EditError for note.edit."""
        with pytest.raises(EditError):
            check_values("note.edit", {}, _AREAS)


class TestProjectAndNoteDue:
    """Due date with a project is valid; due on a note is refused."""

    def test_due_with_project_type_passes(self) -> None:
        """A due date on a note.create with type=project passes."""
        values = {"type": "project", "title": "My Project", "area": "work", "due": _VALID_DATES[0]}
        result = check_values("note.create", values, _AREAS)
        assert result == values

    def test_due_on_note_type_raises(self) -> None:
        """A due date on a note.create with type=note raises EditError."""
        values = {"type": "note", "title": "My Note", "area": "work", "due": _VALID_DATES[0]}
        with pytest.raises(EditError):
            check_values("note.create", values, _AREAS)

    def test_next_action_on_note_type_raises(self) -> None:
        """A next_action on a note.create with type=note raises EditError."""
        values = {"type": "note", "title": "My Note", "area": "work", "next_action": "Do it"}
        with pytest.raises(EditError):
            check_values("note.create", values, _AREAS)
