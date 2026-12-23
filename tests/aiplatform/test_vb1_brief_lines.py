"""Tests for vault_brief.note_lines."""

from datetime import date, timedelta

from aiplatform.personal.brief import LOOKAHEAD_DAYS, NUDGE_DAYS
from aiplatform.personal.vault_brief import note_lines
from aiplatform.vault.notes import Note


def _make_note(
    *,
    kind: str = "task",
    rel: str = "tasks/2024-01-15.md",
    area: str | None = "home",
    due: date | None = None,
    status: str | None = None,
) -> Note:
    """Build a synthetic Note for testing."""
    return Note(
        rel=rel,
        cls="INTERNAL",
        type=kind,
        title="Fix the roof",
        area=area,
        status=status,
        due=due,
    )


# --- task: due_cases ---


def test_task_due_today_included() -> None:
    """A task due today appears in due_cases."""
    today = date(2025, 1, 15)
    note = _make_note(kind="task", due=today)
    result = note_lines(note, today)
    assert len(result) == 1
    assert result[0][0] == "due_cases"
    assert result[0][1].title == "Fix the roof"
    assert result[0][1].when == today.isoformat()
    assert result[0][1].ref == "2024-01-15.md"
    assert result[0][1].domain == "home"


def test_task_due_tomorrow_excluded() -> None:
    """A task due tomorrow is not in due_cases."""
    today = date(2025, 1, 15)
    note = _make_note(kind="task", due=today + timedelta(days=1))
    result = note_lines(note, today)
    assert result == ()


def test_task_due_yesterday_included() -> None:
    """A task due yesterday is overdue and still in due_cases."""
    today = date(2025, 1, 15)
    note = _make_note(kind="task", due=today - timedelta(days=1))
    result = note_lines(note, today)
    assert len(result) == 1
    assert result[0][0] == "due_cases"


# --- task: nudges ---


def test_nudge_waiting_since_old_enough() -> None:
    """A task with waiting_since >= NUDGE_DAYS ago appears in nudges."""
    today = date(2025, 1, 15)
    waiting = today - timedelta(days=NUDGE_DAYS)
    note = _make_note(kind="task", due=today)
    result = note_lines(note, today, waiting_since=waiting)
    sections = {s for s, _ in result}
    assert "nudges" in sections
    nudge_item = next(it for s, it in result if s == "nudges")
    assert nudge_item.when == waiting.isoformat()


def test_nudge_waiting_since_too_recent() -> None:
    """A task with waiting_since < NUDGE_DAYS ago does not appear in nudges."""
    today = date(2025, 1, 15)
    waiting = today - timedelta(days=NUDGE_DAYS - 1)
    note = _make_note(kind="task", due=today)
    result = note_lines(note, today, waiting_since=waiting)
    sections = {s for s, _ in result}
    assert "nudges" not in sections


def test_nudge_no_waiting_since() -> None:
    """Without waiting_since, no nudge is emitted."""
    today = date(2025, 1, 15)
    note = _make_note(kind="task", due=today)
    result = note_lines(note, today)
    sections = {s for s, _ in result}
    assert "nudges" not in sections


def test_nudge_waiting_third_party_no_owner_date() -> None:
    """Waiting on a third party without explicit Owner date is ignored."""
    today = date(2025, 1, 15)
    note = _make_note(kind="task", due=today, status="waiting_on_third_party")
    result = note_lines(note, today)
    sections = {s for s, _ in result}
    assert "nudges" not in sections


# --- dual due + nudge ---


def test_dual_due_and_nudge() -> None:
    """A task due today with old waiting_since yields both sections."""
    today = date(2025, 1, 15)
    waiting = today - timedelta(days=NUDGE_DAYS)
    note = _make_note(kind="task", due=today)
    result = note_lines(note, today, waiting_since=waiting)
    sections = {s for s, _ in result}
    assert "due_cases" in sections
    assert "nudges" in sections
    assert len(result) == 2


# --- obligation ---


def test_obligation_due_within_lookahead() -> None:
    """An obligation due within LOOKAHEAD_DAYS appears in obligations."""
    today = date(2025, 1, 15)
    due = today + timedelta(days=LOOKAHEAD_DAYS)
    note = _make_note(kind="obligation", due=due)
    result = note_lines(note, today)
    assert len(result) == 1
    assert result[0][0] == "obligations"


def test_obligation_due_beyond_lookahead() -> None:
    """An obligation due beyond LOOKAHEAD_DAYS is excluded."""
    today = date(2025, 1, 15)
    due = today + timedelta(days=LOOKAHEAD_DAYS + 1)
    note = _make_note(kind="obligation", due=due)
    result = note_lines(note, today)
    assert result == ()


def test_obligation_overdue_included() -> None:
    """An overdue obligation is included."""
    today = date(2025, 1, 15)
    due = today - timedelta(days=5)
    note = _make_note(kind="obligation", due=due)
    result = note_lines(note, today)
    assert len(result) == 1
    assert result[0][0] == "obligations"


def test_obligation_missing_due_skipped() -> None:
    """An obligation with no due date is skipped."""
    today = date(2025, 1, 15)
    note = _make_note(kind="obligation", due=None)
    result = note_lines(note, today)
    assert result == ()


# --- closed / unrelated types ---


def test_closed_status_excluded() -> None:
    """A closed-status note is excluded regardless of kind."""
    today = date(2025, 1, 15)
    for kind in ("task", "obligation"):
        for status in ("done", "dropped", "someday"):
            note = _make_note(kind=kind, due=today, status=status)
            result = note_lines(note, today, waiting_since=today - timedelta(days=NUDGE_DAYS))
            assert result == ()


def test_open_status_included() -> None:
    """An open-status note due today gives exactly one item."""
    today = date(2025, 1, 15)
    for kind in ("task", "obligation"):
        for status in (None, "active", "waiting"):
            note = _make_note(kind=kind, due=today, status=status)
            result = note_lines(note, today)
            assert len(result) == 1
            expected_section = "due_cases" if kind == "task" else "obligations"
            assert result[0][0] == expected_section


def test_unrelated_type_excluded() -> None:
    """An unrelated type is excluded."""
    today = date(2025, 1, 15)
    note = _make_note(kind="meeting", due=today)
    result = note_lines(note, today)
    assert result == ()


# --- year boundary ---


def test_year_boundary() -> None:
    """Tasks due across year boundary work correctly."""
    today = date(2026, 1, 1)
    note = _make_note(kind="task", due=date(2025, 12, 31))
    result = note_lines(note, today)
    assert len(result) == 1
    assert result[0][0] == "due_cases"


# --- area defaults ---


def test_area_none_defaults_to_empty() -> None:
    """When area is None, domain is empty string."""
    today = date(2025, 1, 15)
    note = _make_note(kind="task", due=today, area=None)
    result = note_lines(note, today)
    assert result[0][1].domain == ""


# --- ref from rel ---


def test_ref_no_class_prefix() -> None:
    """The ref strips the class prefix from rel."""
    today = date(2025, 1, 15)
    note = _make_note(kind="task", due=today, rel="obligations/lease.md")
    result = note_lines(note, today)
    assert result[0][1].ref == "lease.md"
