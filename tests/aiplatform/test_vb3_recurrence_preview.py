"""Tests for vault_schedule.project_due (spec vb3)."""

from datetime import date

import pytest

from aiplatform.personal.recurrence import RuleError
from aiplatform.personal.vault_schedule import project_due
from aiplatform.vault.notes import Note


def _note(
    type: str = "obligation",
    status: str | None = "active",
    due: date | None = None,
    repeat: str | None = None,
) -> Note:
    """Build a synthetic Note for testing."""
    return Note(
        rel="test.md",
        cls="obligation",
        type=type,
        title="Test",
        area=None,
        status=status,
        due=due,
        next_action=None,
        repeat=repeat,
        lead_days=None,
        asset=None,
        priority=None,
        updated=None,
        tasks=(),
    )


# --- Non-obligation / done / dropped / someday ---


def test_non_obligation_returns_none() -> None:
    """A non-obligation note returns None."""
    assert project_due(_note(type="case")) is None


def test_done_returns_none() -> None:
    """A done obligation returns None."""
    assert project_due(_note(status="done")) is None


def test_dropped_returns_none() -> None:
    """A dropped obligation returns None."""
    assert project_due(_note(status="dropped")) is None


def test_someday_returns_none() -> None:
    """A someday obligation returns None."""
    assert project_due(_note(status="someday")) is None


# --- No completion, explicit due preserved ---


def test_explicit_due_preserved() -> None:
    """An explicit due date is preserved when no completion recorded."""
    d = date(2025, 6, 15)
    assert project_due(_note(due=d)) == d


def test_overdue_due_preserved() -> None:
    """A historical overdue due date is preserved."""
    d = date(2020, 1, 1)
    assert project_due(_note(due=d)) == d


# --- No completion, undated recurring with start ---


def test_undated_recurring_with_start() -> None:
    """Undated recurring item uses start as first occurrence."""
    start = date(2025, 1, 1)
    result = project_due(_note(repeat="RRULE:FREQ=WEEKLY"), start=start)
    assert result == start


def test_undated_recurring_no_start_no_due() -> None:
    """Undated recurring with no start and no due returns None."""
    assert project_due(_note(repeat="RRULE:FREQ=WEEKLY")) is None


def test_undated_one_time_no_due() -> None:
    """One-time obligation with no due returns None."""
    assert project_due(_note()) is None


# --- Completed one-time obligation ---


def test_completed_one_time_no_next() -> None:
    """A completed one-time obligation has no next date."""
    last = date(2025, 3, 1)
    assert project_due(_note(), last_done=last) is None


# --- Completed recurring requires start ---


def test_completed_recurring_no_start_raises() -> None:
    """Completed recurring without start raises ValueError."""
    last = date(2025, 3, 1)
    with pytest.raises(ValueError, match="requires start"):
        project_due(_note(repeat="RRULE:FREQ=WEEKLY"), last_done=last)


# --- Invalid repeat rule propagates RuleError ---


def test_invalid_repeat_raises_rule_error() -> None:
    """An invalid repeat rule propagates RuleError."""
    with pytest.raises(RuleError):
        project_due(_note(repeat="RRULE:FREQ=INVALID"), start=date(2025, 1, 1))


# --- Monthly day 31 through February then March ---


def test_monthly_day_31_feb_march() -> None:
    """Monthly day-31 clamps to last day of February, then March 31."""
    start = date(2025, 1, 31)
    last = date(2025, 1, 31)
    result = project_due(
        _note(repeat="RRULE:FREQ=MONTHLY;BYMONTHDAY=31"),
        start=start,
        last_done=last,
    )
    assert result == date(2025, 2, 28)


# --- Yearly leap year ---


def test_yearly_leap_year() -> None:
    """Yearly Feb 29 clamps to Feb 28 in non-leap years."""
    start = date(2024, 2, 29)
    last = date(2024, 2, 29)
    result = project_due(
        _note(repeat="RRULE:FREQ=YEARLY;BYMONTHDAY=29"),
        start=start,
        last_done=last,
    )
    assert result == date(2025, 2, 28)


# --- Closed status ---


def test_closed_status_returns_none() -> None:
    """A closed obligation returns None."""
    assert project_due(_note(status="closed")) is None


# --- Never mutates note ---


def test_note_not_mutated() -> None:
    """project_due never mutates the note."""
    original_due = date(2025, 6, 15)
    n = _note(due=original_due)
    project_due(n)
    assert n.due is original_due
