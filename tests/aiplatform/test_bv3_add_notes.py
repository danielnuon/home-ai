"""The brief's due cases and obligations from vault notes (bv3)."""

import copy
import datetime as dt

from aiplatform.personal import vault_source
from aiplatform.personal.brief import Brief, Group, Item
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import Note


def _make_note(
    rel: str,
    note_type: str,
    title: str,
    area: str = "",
    status: str = "active",
    due: dt.date | None = None,
) -> Note:
    """A minimal note for testing."""
    return Note(
        rel=rel,
        cls=DataClass.INTERNAL,
        type=note_type,
        title=title,
        area=area or None,
        status=status,
        due=due,
    )


def _brief(
    groups: tuple[Group, ...] = (),
    approvals: tuple[Item, ...] = (),
    away: bool = False,
    date_str: str = "2026-02-01",
) -> Brief:
    """A minimal brief."""
    return Brief(
        date=date_str,
        away=away,
        groups=groups,
        approvals=approvals,
    )


def _today() -> dt.date:
    return dt.date(2026, 2, 1)


def test_due_today_task_and_obligation() -> None:
    """A task gives a due_cases line, an obligation due in 3 days an obligations line."""
    today = _today()
    owner = ("owner", "Me")
    task = _make_note(
        "notes/task.md",
        "task",
        "Clean the gutter",
        "home-yard",
        due=today,
    )
    obligation = _make_note(
        "notes/obligation.md",
        "obligation",
        "Pay property tax",
        "home",
        due=today + dt.timedelta(days=3),
    )
    notes = (task, obligation)

    existing_group = Group(
        principal="owner",
        display_name="Me",
        agenda=(Item("Morning standup", "2026-02-01", "cal1", ""),),
    )
    brief = _brief(groups=(existing_group,))

    result = vault_source.add_notes(brief, notes, today, owner)

    # Owner's group should have due_cases and obligations
    assert len(result.groups) == 1
    group = result.groups[0]
    assert group.principal == "owner"
    assert len(group.due_cases) == 1
    assert group.due_cases[0].title == "Clean the gutter"
    assert len(group.obligations) == 1
    assert group.obligations[0].title == "Pay property tax"
    # Agenda should be kept
    assert len(group.agenda) == 1
    assert group.agenda[0].title == "Morning standup"


def test_no_group_for_owner_yet() -> None:
    """A new owner group comes first, before another principal's group."""
    today = _today()
    owner = ("owner", "Me")
    task = _make_note(
        "notes/task.md",
        "task",
        "Clean the gutter",
        "home-yard",
        due=today,
    )
    notes = (task,)

    other_group = Group(
        principal="p2",
        display_name="Second",
        agenda=(Item("Review", "2026-02-01", "cal2", ""),),
    )
    brief = _brief(groups=(other_group,))

    result = vault_source.add_notes(brief, notes, today, owner)

    # Owner group should come first
    assert len(result.groups) == 2
    assert result.groups[0].principal == "owner"
    assert result.groups[1].principal == "p2"
    # Other group unchanged
    assert result.groups[1] == other_group


def test_existing_and_new_sorted() -> None:
    """Existing due cases and new ones are sorted by when, then title."""
    today = _today()
    owner = ("owner", "Me")

    # Existing due case
    existing_group = Group(
        principal="owner",
        display_name="Me",
        due_cases=(Item("Zebra task", today.isoformat(), "existing", "home"),),
    )
    brief = _brief(groups=(existing_group,))

    # New task due on same day but earlier title
    new_task = _make_note(
        "notes/new.md",
        "task",
        "Apple task",
        "home",
        due=today,
    )
    notes = (new_task,)

    result = vault_source.add_notes(brief, notes, today, owner)

    assert len(result.groups[0].due_cases) == 2
    # Sorted by title when when is the same
    assert result.groups[0].due_cases[0].title == "Apple task"
    assert result.groups[0].due_cases[1].title == "Zebra task"


def test_away_true() -> None:
    """When away=True: the task is there, the obligation is not."""
    today = _today()
    owner = ("owner", "Me")
    task = _make_note(
        "notes/task.md",
        "task",
        "Clean the gutter",
        "home-yard",
        due=today,
    )
    obligation = _make_note(
        "notes/obligation.md",
        "obligation",
        "Pay property tax",
        "home",
        due=today + dt.timedelta(days=3),
    )
    notes = (task, obligation)

    brief = _brief(groups=(), away=True)

    result = vault_source.add_notes(brief, notes, today, owner)

    # Should have owner group with due_cases but no obligations
    assert len(result.groups) == 1
    group = result.groups[0]
    assert len(group.due_cases) == 1
    assert group.due_cases[0].title == "Clean the gutter"
    assert len(group.obligations) == 0


def test_nothing_due_empty_notes() -> None:
    """Nothing due, and an empty tuple of notes: the result equals the brief."""
    today = _today()
    owner = ("owner", "Me")
    notes: tuple[Note, ...] = ()
    brief = _brief(groups=(Group("owner", "Me"),))

    result = vault_source.add_notes(brief, notes, today, owner)
    assert result == brief


def test_notes_none_vault_down() -> None:
    """notes None: VAULT_DOWN is the last approval, also when away."""
    today = _today()
    owner = ("owner", "Me")
    brief = _brief(approvals=(Item("Approval 1", None, "a1", ""),))

    result = vault_source.add_notes(brief, None, today, owner)

    # VAULT_DOWN should be last approval
    assert result.approvals == (
        Item("Approval 1", None, "a1", ""),
        vault_source.VAULT_DOWN,
    )
    # Groups should not change
    assert result.groups == brief.groups


def test_notes_none_away_vault_down() -> None:
    """notes None and away: VAULT_DOWN is the last approval, groups do not change."""
    today = _today()
    owner = ("owner", "Me")
    brief = _brief(
        approvals=(Item("Approval 1", None, "a1", ""),),
        groups=(Group("owner", "Me"),),
        away=True,
    )

    result = vault_source.add_notes(brief, None, today, owner)

    assert result.approvals == (
        Item("Approval 1", None, "a1", ""),
        vault_source.VAULT_DOWN,
    )
    assert result.groups == brief.groups


def test_brief_unchanged() -> None:
    """The brief passed in is equal to a copy made before the call."""
    today = _today()
    owner = ("owner", "Me")
    task = _make_note(
        "notes/task.md",
        "task",
        "Clean the gutter",
        "home-yard",
        due=today,
    )
    notes = (task,)
    brief = _brief(groups=(Group("owner", "Me"),))
    brief_copy = copy.deepcopy(brief)

    vault_source.add_notes(brief, notes, today, owner)

    assert brief == brief_copy
