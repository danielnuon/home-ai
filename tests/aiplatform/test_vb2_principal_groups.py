"""Tests for vault_brief.note_groups."""

from datetime import date, timedelta

import pytest

from aiplatform.personal.vault_brief import note_groups
from aiplatform.vault.notes import Note


def _note(
    *,
    rel: str = "tasks/2024-01-15.md",
    title: str = "Fix the roof",
    area: str | None = "home",
    due: date | None = None,
    note_type: str = "task",
) -> Note:
    """Build a synthetic Note for testing."""
    return Note(
        rel=rel,
        cls="INTERNAL",
        type=note_type,
        title=title,
        area=area,
        due=due,
    )


TODAY = date(2025, 1, 15)
PRINCIPALS = {"alice": "Alice Smith", "bob": "Bob Jones"}


# --- ordinary case: one-shot row ---


def test_one_shot_row() -> None:
    """A single row produces one group with one due_case."""
    note = _note(rel="tasks/001.md", title="Buy milk", due=TODAY)
    rows = [("alice", note, None)]
    result = note_groups(rows, PRINCIPALS, TODAY)
    assert len(result) == 1
    assert result[0].principal == "alice"
    assert result[0].display_name == "Alice Smith"
    assert len(result[0].due_cases) == 1
    assert result[0].due_cases[0].title == "Buy milk"


# --- two principals ---


def test_two_principals() -> None:
    """Rows for two principals produce two groups."""
    note_a = _note(rel="tasks/001.md", title="Task A", due=TODAY)
    note_b = _note(rel="tasks/002.md", title="Task B", due=TODAY)
    rows = [("alice", note_a, None), ("bob", note_b, None)]
    result = note_groups(rows, PRINCIPALS, TODAY)
    assert len(result) == 2
    assert result[0].principal == "alice"
    assert result[1].principal == "bob"


# --- different display and id ---


def test_different_display_and_id() -> None:
    """Display name comes from principals mapping, not from note."""
    note = _note(rel="tasks/001.md", title="Task", due=TODAY)
    rows = [("alice", note, None)]
    result = note_groups(rows, {"alice": "Alice M."}, TODAY)
    assert result[0].display_name == "Alice M."
    assert result[0].principal == "alice"


# --- empty mapping ---


def test_empty_mapping() -> None:
    """An empty principals mapping with no rows returns empty tuple."""
    result = note_groups([], {}, TODAY)
    assert result == ()


# --- duplicate (note.cls, note.rel) ---


def test_duplicate_raises() -> None:
    """Duplicate (cls, rel) raises ValueError."""
    note = _note(rel="tasks/001.md", title="Task", due=TODAY)
    rows = [("alice", note, None), ("alice", note, None)]
    with pytest.raises(ValueError, match="duplicate"):
        note_groups(rows, PRINCIPALS, TODAY)


# --- unknown principal ---


def test_unknown_principal_raises() -> None:
    """An unknown principal id raises ValueError."""
    note = _note(rel="tasks/001.md", title="Task", due=TODAY)
    rows = [("charlie", note, None)]
    with pytest.raises(ValueError, match="unknown principal"):
        note_groups(rows, PRINCIPALS, TODAY)


# --- blank principal ---


def test_blank_principal_raises() -> None:
    """A blank principal id raises ValueError."""
    note = _note(rel="tasks/001.md", title="Task", due=TODAY)
    rows = [("", note, None)]
    with pytest.raises(ValueError, match="blank"):
        note_groups(rows, PRINCIPALS, TODAY)


# --- away mode: only due_cases ---


def test_away_keeps_only_due_cases() -> None:
    """When away is True, only due_cases are kept."""
    note = _note(rel="tasks/001.md", title="Task", due=TODAY)
    rows = [("alice", note, None)]
    result = note_groups(rows, PRINCIPALS, TODAY, away=True)
    assert len(result) == 1
    assert len(result[0].due_cases) == 1
    assert result[0].obligations == ()
    assert result[0].nudges == ()


# --- tie sorting ---


def test_tie_sorting() -> None:
    """Items with same when are sorted by title then ref."""
    note1 = _note(rel="tasks/003.md", title="Zebra", due=TODAY)
    note2 = _note(rel="tasks/001.md", title="Apple", due=TODAY)
    note3 = _note(rel="tasks/002.md", title="Apple", due=TODAY)
    rows = [
        ("alice", note1, None),
        ("alice", note2, None),
        ("alice", note3, None),
    ]
    result = note_groups(rows, PRINCIPALS, TODAY)
    items = result[0].due_cases
    assert len(items) == 3
    assert items[0].title == "Apple"
    assert items[0].ref == "001.md"
    assert items[1].title == "Apple"
    assert items[1].ref == "002.md"
    assert items[2].title == "Zebra"


# --- obligation ---


def test_obligation_included() -> None:
    """An obligation due within LOOKAHEAD_DAYS appears in obligations."""
    from aiplatform.personal.brief import LOOKAHEAD_DAYS

    due = TODAY + timedelta(days=LOOKAHEAD_DAYS)
    note = _note(
        rel="obligations/lease.md",
        title="Pay rent",
        note_type="obligation",
        due=due,
    )
    rows = [("alice", note, None)]
    result = note_groups(rows, PRINCIPALS, TODAY)
    assert len(result) == 1
    assert len(result[0].obligations) == 1
    assert result[0].obligations[0].title == "Pay rent"


# --- ordered by principals mapping ---


def test_groups_ordered_by_principals() -> None:
    """Groups are ordered by the principals mapping order."""
    note_a = _note(rel="tasks/001.md", title="Task A", due=TODAY)
    note_b = _note(rel="tasks/002.md", title="Task B", due=TODAY)
    rows = [("bob", note_b, None), ("alice", note_a, None)]
    result = note_groups(rows, PRINCIPALS, TODAY)
    assert result[0].principal == "alice"
    assert result[1].principal == "bob"


# --- omit empty groups ---


def test_omit_empty_groups() -> None:
    """Principals with no items are omitted."""
    note = _note(rel="tasks/001.md", title="Task", due=TODAY)
    rows = [("alice", note, None)]
    result = note_groups(rows, PRINCIPALS, TODAY)
    assert len(result) == 1
    assert result[0].principal == "alice"


# --- closed type excluded ---


def test_closed_type_excluded() -> None:
    """A closed-type note produces no items."""
    note = _note(
        rel="tasks/001.md",
        title="Done task",
        note_type="done",
        due=TODAY,
    )
    rows = [("alice", note, None)]
    result = note_groups(rows, PRINCIPALS, TODAY)
    assert result == ()


# --- nudges ---


def test_nudges_included() -> None:
    """A task waiting long enough appears in nudges."""
    from aiplatform.personal.brief import NUDGE_DAYS

    waiting = TODAY - timedelta(days=NUDGE_DAYS)
    note = _note(rel="tasks/001.md", title="Waiting task", due=TODAY)
    rows = [("alice", note, waiting)]
    result = note_groups(rows, PRINCIPALS, TODAY)
    assert len(result) == 1
    assert len(result[0].nudges) == 1
    assert result[0].nudges[0].title == "Waiting task"


# --- away omits nudges ---


def test_away_omits_nudges() -> None:
    """When away is True, nudges are not kept."""
    from aiplatform.personal.brief import NUDGE_DAYS

    waiting = TODAY - timedelta(days=NUDGE_DAYS)
    note = _note(rel="tasks/001.md", title="Waiting task", due=TODAY)
    rows = [("alice", note, waiting)]
    result = note_groups(rows, PRINCIPALS, TODAY, away=True)
    assert len(result) == 1
    assert result[0].nudges == ()
