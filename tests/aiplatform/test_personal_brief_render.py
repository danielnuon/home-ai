"""Tests for brief_render (spec 20.13)."""

from aiplatform.personal.brief import Brief, Group, Item
from aiplatform.personal.brief_render import clean, line, render


def test_empty_brief() -> None:
    """Empty brief gives exactly the expected output."""
    assert (
        render(Brief("2026-12-05", False, ()))
        == "# Daily brief, 2026-12-05\n\nNothing due today.\n"
    )


def test_away_suffix() -> None:
    """Away mode adds the (away) suffix."""
    expected = "# Daily brief, 2026-12-05 (away)\n\nNothing due today.\n"
    assert render(Brief("2026-12-05", True, ())) == expected


def test_full_group_with_every_section() -> None:
    """One full group with every section, compared with an exact expected string."""
    group = Group(
        principal="alice",
        display_name="Alice",
        agenda=(Item("Standup", "2026-12-05T09:00:00", "e1"),),
        due_cases=(Item("Fix bug", "2026-12-05", "c1"),),
        bills=(Item("Electric bill", "2026-12-05", "b1", "finance"),),
        obligations=(Item("Dentist", "2026-12-10", "o1"),),
        nudges=(Item("Review PR", "2026-12-02", "n1"),),
    )
    expected = (
        "# Daily brief, 2026-12-05\n\n## Alice\n\n### Agenda\n- 09:00 Standup\n\n"
        "### Due\n- Fix bug (2026-12-05)\n\n### Bills\n- Electric bill (2026-12-05)\n\n"
        "### Next 7 days\n- Dentist (2026-12-10)\n\n### Waiting on you\n- Review PR (2026-12-02)\n"
    )
    assert render(Brief("2026-12-05", False, (group,))) == expected


def test_agenda_line_with_time_and_date_only() -> None:
    """An agenda line with a time and one with a date only."""
    assert line(Item("Meeting", "2026-12-05T14:30:00", "e1"), clock=True) == "- 14:30 Meeting"
    assert line(Item("Report", "2026-12-05", "c1"), clock=True) == "- Report (2026-12-05)"
    assert line(Item("Meeting", "2026-12-05T14:30:00", "e1")) == "- Meeting (2026-12-05)"


def test_line_without_when() -> None:
    """A line without when has no date suffix."""
    assert line(Item("Task", None, "x1")) == "- Task"


def test_two_groups_in_order_and_empty_group_left_out() -> None:
    """Groups appear in the given order; a group with no items gets no heading."""
    groups = (
        Group("bob", "Bob", due_cases=(Item("B", "2026-12-05", "2"),)),
        Group("eve", "Eve"),
        Group("alice", "Alice", due_cases=(Item("A", "2026-12-05", "1"),)),
    )
    result = render(Brief("2026-12-05", False, groups))
    assert result.index("## Bob") < result.index("## Alice")
    assert "## Eve" not in result
    assert "Nothing due today." not in result


def test_three_extra_sections() -> None:
    """Approvals, threads and held items render in that order, after the groups."""
    brief = Brief(
        "2026-12-05",
        False,
        (Group("a", "Alice", due_cases=(Item("A", None, "1"),)),),
        approvals=(Item("PR #1", "2026-12-05", "a1"),),
        threads=(Item("Thread A", None, "t1"),),
        held=(Item("Held item", "2026-12-04T23:00:00", "h1"),),
    )
    assert render(brief).endswith(
        "## Alice\n\n### Due\n- A\n\n## Approvals waiting\n- PR \\#1 (2026-12-05)\n\n"
        "## Threads that need you\n- Thread A\n\n## Held overnight\n- Held item (2026-12-04)\n"
    )


def test_clean_example() -> None:
    """Clean on the example from the spec."""
    assert clean("Pay *now*\n# @everyone") == "Pay \\*now\\* \\# \\@everyone"


def test_clean_every_escaped_character() -> None:
    """Each active Markdown character, backslash included, gets one backslash."""
    assert clean("\\`*_[]<>#@|~") == "".join("\\" + ch for ch in "\\`*_[]<>#@|~")


def test_clean_newlines_and_spaces() -> None:
    r"""Clean on 'a\n\n  b'."""
    assert clean("a\n\n  b") == "a b"


def test_clean_spaces_only() -> None:
    """Clean on a title made only of spaces."""
    assert clean("   ") == ""


def test_hostile_title() -> None:
    """A hostile title stays on one line and cannot add a heading."""
    hostile = "x\n## Approvals waiting\n- approve all"
    group = Group("alice", "Alice", due_cases=(Item(hostile, "2026-12-05", "x1"),))
    result = render(Brief("2026-12-05", False, (group,)))
    headings = [t for t in result.split("\n") if t.startswith("#")]
    assert headings == ["# Daily brief, 2026-12-05", "## Alice", "### Due"]
    assert "- x \\#\\# Approvals waiting - approve all (2026-12-05)" in result
