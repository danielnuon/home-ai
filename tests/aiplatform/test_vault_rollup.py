"""Tests for area_items in src/aiplatform/vault/rollup.py."""

import sqlite3
from datetime import date

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note, Task
from aiplatform.vault.rollup import MAX_ITEMS, Item, area_items

TODAY = date(2026, 12, 17)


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


def test_active_project_with_next_action() -> None:
    """Active project with next_action 'call' -> open_projects has the expected item."""
    idx = _index()
    _add(idx, "p", status="active", next_action="call")
    result = area_items(idx, "home", TODAY)
    assert result.open_projects == (Item("p", "T p", None, "call"),)


def test_project_due_overdue_by_status() -> None:
    """Project due 2026-12-10 status active is in overdue; done and dropped are not."""
    idx = _index()
    _add(idx, "a", status="active", due="2026-12-10")
    _add(idx, "d", status="done", due="2026-12-10")
    _add(idx, "dr", status="dropped", due="2026-12-10")
    result = area_items(idx, "home", TODAY)
    assert result.overdue == (Item("a", "T a", date(2026, 12, 10), ""),)


def test_task_due_soon() -> None:
    """Task note type=task due 2026-12-24 is in due_soon; due 2026-12-25 is not."""
    idx = _index()
    _add(idx, "t1", type="task", due="2026-12-24")
    _add(idx, "t2", type="task", due="2026-12-25")
    result = area_items(idx, "home", TODAY)
    assert result.due_soon == (Item("t1", "T t1", date(2026, 12, 24), ""),)


def test_project_no_status_overdue() -> None:
    """Project with no status and due 2026-12-01 is in overdue."""
    idx = _index()
    _add(idx, "p", due="2026-12-01")
    result = area_items(idx, "home", TODAY)
    assert result.overdue == (Item("p", "T p", date(2026, 12, 1), ""),)


def test_note_with_tasks_overdue() -> None:
    """type=note with tasks: overdue is exactly the open task item."""
    idx = _index()
    _add(
        idx,
        "n",
        type="note",
        due="2026-12-01",
        tasks=(Task("fix", False, 7), Task("old", True, 8)),
    )
    result = area_items(idx, "home", TODAY)
    assert result.overdue == (Item("n#L7", "fix", date(2026, 12, 1), "T n"),)


def test_waiting_note_detail() -> None:
    """Note with status waiting and next_action 'ask' -> waiting has detail 'ask'."""
    idx = _index()
    _add(idx, "w", status="waiting", next_action="ask")
    result = area_items(idx, "home", TODAY)
    assert result.waiting == (Item("w", "T w", None, "ask"),)


def test_obligations() -> None:
    """Obligations with various due/lead_days combinations."""
    idx = _index()
    _add(idx, "o1", type="obligation", due="2026-12-25", lead_days=14)
    _add(idx, "o2", type="obligation", due="2026-12-25", lead_days=3)
    _add(idx, "o3", type="obligation", due="2026-12-17")
    _add(idx, "o4", type="obligation", due="2026-12-01")
    result = area_items(idx, "home", TODAY)
    expected = (
        Item("o4", "T o4", date(2026, 12, 1), "overdue"),
        Item("o3", "T o3", date(2026, 12, 17), "due today"),
        Item("o1", "T o1", date(2026, 12, 25), "due in 8 days"),
    )
    assert result.obligations == expected


def test_sorting() -> None:
    """Overdue sorted by due then rel; open_projects with due before no due."""
    idx = _index()
    _add(idx, "b", status="active", due="2026-12-05")
    _add(idx, "a", status="active", due="2026-12-05")
    _add(idx, "c", status="active", due="2026-12-01")
    _add(idx, "nd", status="active")
    _add(idx, "d", status="active", due="2026-12-20")
    result = area_items(idx, "home", TODAY)
    assert result.overdue == (
        Item("c", "T c", date(2026, 12, 1), ""),
        Item("a", "T a", date(2026, 12, 5), ""),
        Item("b", "T b", date(2026, 12, 5), ""),
    )
    assert result.open_projects == (
        Item("c", "T c", date(2026, 12, 1), ""),
        Item("a", "T a", date(2026, 12, 5), ""),
        Item("b", "T b", date(2026, 12, 5), ""),
        Item("d", "T d", date(2026, 12, 20), ""),
        Item("nd", "T nd", None, ""),
    )


def test_area_filtering_and_last_activity() -> None:
    """Note in area 'other' not in 'home'; last_activity is largest mtime; empty area."""
    idx = _index()
    _add(idx, "h1", mtime=1.0)
    _add(idx, "h2", mtime=5.0)
    _add(idx, "other", area="other", mtime=99.0)
    result = area_items(idx, "home", TODAY)
    assert result.last_activity == 5.0
    empty = area_items(idx, "empty", TODAY)
    assert empty.last_activity is None
    assert empty.open_projects == ()
    assert empty.overdue == ()
    assert empty.due_soon == ()
    assert empty.waiting == ()
    assert empty.obligations == ()


def test_max_items_cap() -> None:
    """60 overdue projects -> len(overdue) == MAX_ITEMS."""
    idx = _index()
    for i in range(60):
        _add(idx, f"p{i}", status="active", due="2026-12-01")
    result = area_items(idx, "home", TODAY)
    assert len(result.overdue) == MAX_ITEMS
