"""Tests for area_items calendar boundaries near leap day and New Year."""

import sqlite3
from datetime import date

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note, Task
from aiplatform.vault.rollup import Item, area_items


def _index() -> Index:
    """A migrated in-memory index."""
    idx = Index(sqlite3.connect(":memory:", isolation_level=None))
    idx.migrate()
    return idx


def _add(idx: Index, rel: str, mtime: float = 1.0, **fields: object) -> None:
    """Index one note in area ``home`` unless ``area`` is given; type defaults to project."""
    fields.setdefault("type", "project")
    fields.setdefault("area", "home")
    due = fields.get("due")
    if isinstance(due, str):
        fields["due"] = date.fromisoformat(due)
    idx.upsert(
        Note(rel=rel, cls=DataClass.INTERNAL, title=f"T {rel}", **fields),  # type: ignore[arg-type]
        "body",
        mtime,
    )


class TestLeapDayBoundaries:
    """Rollup behaviour at February 29 leap-day boundaries."""

    def test_leap_day_inclusion_at_today(self) -> None:
        """Task due 2028-02-29 is in due_soon when today is 2028-02-29."""
        idx = _index()
        _add(idx, "leap", type="task", due="2028-02-29")
        result = area_items(idx, "home", date(2028, 2, 29))
        assert result.due_soon == (Item("leap", "T leap", date(2028, 2, 29), ""),)

    def test_leap_day_inclusion_at_plus7(self) -> None:
        """Task due 2028-02-29 is in due_soon when today is 2028-02-22 (+7 days)."""
        idx = _index()
        _add(idx, "leap", type="task", due="2028-02-29")
        result = area_items(idx, "home", date(2028, 2, 22))
        # today + 7 = Feb 29, so Feb 29 is included
        assert result.due_soon == (Item("leap", "T leap", date(2028, 2, 29), ""),)

    def test_leap_day_exclusion_at_plus8(self) -> None:
        """Task due 2028-02-29 is not in due_soon when today is 2028-02-21 (+8 days)."""
        idx = _index()
        _add(idx, "leap", type="task", due="2028-02-29")
        result = area_items(idx, "home", date(2028, 2, 21))
        # today + 7 = Feb 28, so Feb 29 is excluded
        assert result.due_soon == ()

    def test_leap_day_overdue_yesterday(self) -> None:
        """Task due 2028-02-29 is overdue when today is 2028-03-01."""
        idx = _index()
        _add(idx, "leap", type="task", due="2028-02-29")
        result = area_items(idx, "home", date(2028, 3, 1))
        assert result.overdue == (Item("leap", "T leap", date(2028, 2, 29), ""),)


class TestNewYearBoundaries:
    """Rollup behaviour at December 31 / January 1 year boundaries."""

    def test_new_year_inclusion_at_today(self) -> None:
        """Task due 2027-01-01 is in due_soon when today is 2027-01-01."""
        idx = _index()
        _add(idx, "ny", type="task", due="2027-01-01")
        result = area_items(idx, "home", date(2027, 1, 1))
        assert result.due_soon == (Item("ny", "T ny", date(2027, 1, 1), ""),)

    def test_new_year_inclusion_at_plus7(self) -> None:
        """Task due 2027-01-01 is in due_soon when today is 2026-12-25 (+7 days)."""
        idx = _index()
        _add(idx, "ny", type="task", due="2027-01-01")
        result = area_items(idx, "home", date(2026, 12, 25))
        # today + 7 = Jan 1, so Jan 1 is included
        assert result.due_soon == (Item("ny", "T ny", date(2027, 1, 1), ""),)

    def test_new_year_exclusion_at_plus8(self) -> None:
        """Task due 2027-01-02 is not in due_soon when today is 2026-12-25 (+8 days)."""
        idx = _index()
        _add(idx, "ny2", type="task", due="2027-01-02")
        result = area_items(idx, "home", date(2026, 12, 25))
        # today + 7 = Jan 1, so Jan 2 is excluded
        assert result.due_soon == ()

    def test_new_year_overdue_yesterday(self) -> None:
        """Task due 2027-01-01 is overdue when today is 2027-01-02."""
        idx = _index()
        _add(idx, "ny", type="task", due="2027-01-01")
        result = area_items(idx, "home", date(2027, 1, 2))
        assert result.overdue == (Item("ny", "T ny", date(2027, 1, 1), ""),)


class TestChecklistBoundaries:
    """Open vs closed checklist entries with line anchors."""

    def test_open_checklist_included(self) -> None:
        """Open checklist task (done=0) appears with line anchor in overdue."""
        idx = _index()
        _add(
            idx,
            "n",
            type="note",
            due="2028-02-28",
            tasks=(Task("open task", False, 1), Task("closed task", True, 2)),
        )
        result = area_items(idx, "home", date(2028, 2, 29))
        assert result.overdue == (Item("n#L1", "open task", date(2028, 2, 28), "T n"),)

    def test_closed_checklist_excluded(self) -> None:
        """Closed checklist task (done=1) does not appear in overdue."""
        idx = _index()
        _add(
            idx,
            "n",
            type="note",
            due="2028-02-28",
            tasks=(Task("closed task", True, 1),),
        )
        result = area_items(idx, "home", date(2028, 2, 29))
        assert result.overdue == ()


class TestObligationLeadWindow:
    """Obligation lead-window on its exact first day and one day earlier."""

    def test_obligation_on_lead_first_day(self) -> None:
        """Obligation appears on the exact first day of its lead window."""
        idx = _index()
        _add(idx, "o1", type="obligation", due="2028-03-01", lead_days=7)
        # today = Feb 23, due - lead_days = Feb 23, so it should appear
        result = area_items(idx, "home", date(2028, 2, 23))
        assert result.obligations == (Item("o1", "T o1", date(2028, 3, 1), "due in 7 days"),)

    def test_obligation_one_day_earlier_excluded(self) -> None:
        """Obligation is excluded one day before its lead window starts."""
        idx = _index()
        _add(idx, "o1", type="obligation", due="2028-03-01", lead_days=7)
        # today = Feb 22, due - lead_days = Feb 23, so it should NOT appear
        result = area_items(idx, "home", date(2028, 2, 22))
        assert result.obligations == ()


class TestNegativeControl:
    """Second area as negative control: notes in other area should not appear."""

    def test_other_area_not_in_home(self) -> None:
        """Note in area 'work' does not appear in 'home' rollup."""
        idx = _index()
        _add(idx, "w1", area="work", type="task", due="2028-02-29")
        result = area_items(idx, "home", date(2028, 2, 29))
        assert result.due_soon == ()
        # But it should appear in 'work'
        result_work = area_items(idx, "work", date(2028, 2, 29))
        assert result_work.due_soon == (Item("w1", "T w1", date(2028, 2, 29), ""),)
