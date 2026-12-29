"""Merge existing due items with missing dates before dated items."""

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


def test_missing_when_items_sorted_first_then_by_title() -> None:
    """Missing when items sort before dated items, with title tie-break."""
    today = _today()
    owner = ("owner", "Me")

    # Existing due cases: some with None when, some dated, unsorted
    existing_group = Group(
        principal="owner",
        display_name="Me",
        due_cases=(
            Item("Zebra dated", today.isoformat(), "r1", "home"),
            Item("Alpha missing", None, "r2", "home"),
            Item("Beta missing", None, "r3", "home"),
        ),
        obligations=(
            Item("Zebra obligation", today.isoformat(), "o1", "home"),
            Item("Alpha obligation", None, "o2", "home"),
        ),
    )
    brief = _brief(groups=(existing_group,))

    # New notes: one task due today, one obligation due in future
    new_task = _make_note(
        "notes/new_task.md",
        "task",
        "Apple new",
        "home",
        due=today,
    )
    new_obligation = _make_note(
        "notes/new_obligation.md",
        "obligation",
        "Beta obligation future",
        "home",
        due=today + dt.timedelta(days=5),
    )
    notes = (new_task, new_obligation)

    result = vault_source.add_notes(brief, notes, today, owner)

    assert len(result.groups) == 1
    group = result.groups[0]

    # due_cases: None first (Alpha missing, Beta missing), then dated sorted by title
    expected_due = (
        Item("Alpha missing", None, "r2", "home"),
        Item("Beta missing", None, "r3", "home"),
        Item("Apple new", today.isoformat(), "new_task.md", "home"),
        Item("Zebra dated", today.isoformat(), "r1", "home"),
    )
    assert group.due_cases == expected_due

    # obligations: None first (Alpha obligation), then dated
    expected_obl = (
        Item("Alpha obligation", None, "o2", "home"),
        Item("Zebra obligation", today.isoformat(), "o1", "home"),
        Item(
            "Beta obligation future",
            (today + dt.timedelta(days=5)).isoformat(),
            "new_obligation.md",
            "home",
        ),
    )
    assert group.obligations == expected_obl


def test_reverse_order_ties_sorted_correctly() -> None:
    """Items given in reverse order are sorted correctly by when then title."""
    today = _today()
    owner = ("owner", "Me")

    existing_group = Group(
        principal="owner",
        display_name="Me",
        due_cases=(
            Item("Z", today.isoformat(), "r1", ""),
            Item("Y", today.isoformat(), "r2", ""),
            Item("X", today.isoformat(), "r3", ""),
        ),
    )
    brief = _brief(groups=(existing_group,))

    # New items also in reverse order for same date
    new_task1 = _make_note("notes/n1.md", "task", "C", "home", due=today)
    new_task2 = _make_note("notes/n2.md", "task", "B", "home", due=today)
    notes = (new_task1, new_task2)

    result = vault_source.add_notes(brief, notes, today, owner)

    group = result.groups[0]
    # All same date, so sorted by title: B, C, X, Y, Z
    expected = (
        Item("B", today.isoformat(), "n2.md", "home"),
        Item("C", today.isoformat(), "n1.md", "home"),
        Item("X", today.isoformat(), "r3", ""),
        Item("Y", today.isoformat(), "r2", ""),
        Item("Z", today.isoformat(), "r1", ""),
    )
    assert group.due_cases == expected


def test_unrelated_groups_unchanged() -> None:
    """Groups for other principals are preserved unchanged."""
    today = _today()
    owner = ("owner", "Me")

    other_group = Group(
        principal="p2",
        display_name="Second",
        due_cases=(Item("Other task", today.isoformat(), "r99", ""),),
    )
    existing_owner = Group(
        principal="owner",
        display_name="Me",
        due_cases=(Item("Own task", today.isoformat(), "r1", ""),),
    )
    brief = _brief(groups=(existing_owner, other_group))

    new_task = _make_note("notes/new.md", "task", "New task", "home", due=today)
    notes = (new_task,)

    result = vault_source.add_notes(brief, notes, today, owner)

    assert len(result.groups) == 2
    assert result.groups[0].principal == "owner"
    assert result.groups[1] == other_group


def test_input_brief_unchanged() -> None:
    """The input brief is not mutated by add_notes."""
    today = _today()
    owner = ("owner", "Me")

    existing_group = Group(
        principal="owner",
        display_name="Me",
        due_cases=(Item("Existing", today.isoformat(), "r1", ""),),
    )
    brief = _brief(groups=(existing_group,))
    brief_copy = copy.deepcopy(brief)

    new_task = _make_note("notes/new.md", "task", "New", "home", due=today)
    notes = (new_task,)

    vault_source.add_notes(brief, notes, today, owner)

    assert brief == brief_copy


def test_empty_when_string_preserved() -> None:
    """Items with empty string when sort before dated items."""
    today = _today()
    owner = ("owner", "Me")

    existing_group = Group(
        principal="owner",
        display_name="Me",
        due_cases=(
            Item("Dated item", today.isoformat(), "r1", ""),
            Item("Empty when item", "", "r2", ""),
        ),
    )
    brief = _brief(groups=(existing_group,))

    new_task = _make_note("notes/new.md", "task", "Another item", "home", due=today)
    notes = (new_task,)

    result = vault_source.add_notes(brief, notes, today, owner)

    group = result.groups[0]
    # Empty string "" sorts before date "2026-..."
    # "" and "2026-02-01" have different sort keys: "" < "2026-..."
    assert len(group.due_cases) == 3
    assert group.due_cases[0].title == "Empty when item"
    assert group.due_cases[0].when == ""
    assert group.due_cases[1].title == "Another item"
    assert group.due_cases[1].when == today.isoformat()
    assert group.due_cases[2].title == "Dated item"


def test_missing_when_none_before_empty_string() -> None:
    """Items with None when sort before empty string when (None maps to "")."""
    today = _today()
    owner = ("owner", "Me")

    existing_group = Group(
        principal="owner",
        display_name="Me",
        due_cases=(
            Item("None when", None, "r1", ""),
            Item("Empty when", "", "r2", ""),
        ),
    )
    brief = _brief(groups=(existing_group,))

    new_task = _make_note("notes/new.md", "task", "New", "home", due=today)
    notes = (new_task,)

    result = vault_source.add_notes(brief, notes, today, owner)

    group = result.groups[0]
    # Both None and "" map to "" for sorting, so title tie-break: Empty when < None when < New
    assert len(group.due_cases) == 3
    assert group.due_cases[0].title == "Empty when"
    assert group.due_cases[0].when == ""
    assert group.due_cases[1].title == "None when"
    assert group.due_cases[1].when is None
    assert group.due_cases[2].title == "New"
    assert group.due_cases[2].when == today.isoformat()


def test_mixed_missing_dated_ties_reverse() -> None:
    """Comprehensive test: missing, dated, ties in reverse order all mixed."""
    today = _today()
    owner = ("owner", "Me")

    existing_group = Group(
        principal="owner",
        display_name="Me",
        due_cases=(
            Item("D later", (today + dt.timedelta(days=1)).isoformat(), "r1", ""),
            Item("D earlier", today.isoformat(), "r2", ""),
            Item("Missing 2", None, "r3", ""),
            Item("D same Z", today.isoformat(), "r4", ""),
            Item("Missing 1", None, "r5", ""),
        ),
        obligations=(
            Item("O dated later", (today + dt.timedelta(days=2)).isoformat(), "o1", ""),
            Item("O missing", None, "o2", ""),
            Item("O dated today", today.isoformat(), "o3", ""),
        ),
    )
    brief = _brief(groups=(existing_group,))

    new_task = _make_note("notes/new_task.md", "task", "D same A", "home", due=today)
    new_obligation = _make_note("notes/new_obs.md", "obligation", "O same A", "home", due=today)
    notes = (new_task, new_obligation)

    result = vault_source.add_notes(brief, notes, today, owner)

    group = result.groups[0]

    # due_cases: None first (title sorted), then today (title sorted), then future
    expected_due = (
        Item("Missing 1", None, "r5", ""),
        Item("Missing 2", None, "r3", ""),
        Item("D earlier", today.isoformat(), "r2", ""),
        Item("D same A", today.isoformat(), "new_task.md", "home"),
        Item("D same Z", today.isoformat(), "r4", ""),
        Item("D later", (today + dt.timedelta(days=1)).isoformat(), "r1", ""),
    )
    assert group.due_cases == expected_due

    # obligations: None first, then today, then future
    expected_obl = (
        Item("O missing", None, "o2", ""),
        Item("O dated today", today.isoformat(), "o3", ""),
        Item("O same A", today.isoformat(), "new_obs.md", "home"),
        Item("O dated later", (today + dt.timedelta(days=2)).isoformat(), "o1", ""),
    )
    assert group.obligations == expected_obl
