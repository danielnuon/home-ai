"""Tests for brief_notes in aiplatform.aivault.listings."""

import sqlite3
from unittest.mock import patch

from aiplatform.aivault.listings import LISTED_TITLE_MAX, brief_notes
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note


def _make_index() -> Index:
    conn = sqlite3.connect(":memory:", isolation_level=None)
    index = Index(conn)
    index.migrate()
    return index


def _note(
    rel: str,
    title: str,
    type: str = "note",
    area: str | None = None,
    status: str | None = None,
    due: str | None = None,
    updated: str | None = None,
) -> Note:
    return Note(
        rel=rel,
        cls=DataClass.PUBLIC,
        type=type,
        title=title,
        area=area,
        status=status,
        due=None if due is None else __import__("datetime").date.fromisoformat(due),
        updated=None if updated is None else __import__("datetime").datetime.fromisoformat(updated),
    )


class TestBriefNotesBasic:
    """Basic functionality of brief_notes."""

    def test_empty_index_returns_empty_list(self) -> None:
        """An empty index gives []."""
        index = _make_index()
        result = brief_notes(index.conn, [])
        assert result == []

    def test_open_task_in_result(self) -> None:
        """An open task is in the result."""
        index = _make_index()
        index.upsert(_note("tasks/abc", "My Task", type="task"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert len(result) == 1
        assert result[0]["type"] == "task"
        assert result[0]["rel"] == "tasks/abc"

    def test_open_project_in_result(self) -> None:
        """An open project is in the result."""
        index = _make_index()
        index.upsert(_note("projects/xyz", "My Project", type="project"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert len(result) == 1
        assert result[0]["type"] == "project"

    def test_open_obligation_in_result(self) -> None:
        """An open obligation is in the result."""
        index = _make_index()
        index.upsert(_note("obligations/def", "My Obligation", type="obligation"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert len(result) == 1
        assert result[0]["type"] == "obligation"

    def test_done_task_is_out(self) -> None:
        """A done task is not in the result."""
        index = _make_index()
        index.upsert(_note("tasks/done", "Done Task", type="task", status="done"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert result == []

    def test_dropped_task_is_out(self) -> None:
        """A dropped task is not in the result."""
        index = _make_index()
        index.upsert(_note("tasks/drop", "Drop Task", type="task", status="dropped"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert result == []

    def test_someday_task_is_out(self) -> None:
        """A someday task is not in the result."""
        index = _make_index()
        index.upsert(
            _note("tasks/someday", "Someday Task", type="task", status="someday"), "body", 1.0
        )
        result = brief_notes(index.conn, [])
        assert result == []

    def test_task_without_status_is_in(self) -> None:
        """A task without a status counts as open and is in."""
        index = _make_index()
        index.upsert(_note("tasks/open", "Open Task", type="task"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert len(result) == 1
        assert result[0]["status"] is None

    def test_sorted_by_rel(self) -> None:
        """Results are sorted by rel."""
        index = _make_index()
        index.upsert(_note("tasks/z", "Z Task", type="task"), "body", 1.0)
        index.upsert(_note("tasks/a", "A Task", type="task"), "body", 1.0)
        index.upsert(_note("tasks/m", "M Task", type="task"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert len(result) == 3
        assert result[0]["rel"] == "tasks/a"
        assert result[1]["rel"] == "tasks/m"
        assert result[2]["rel"] == "tasks/z"


class TestBriefNotesTypeFiltering:
    """Type filtering: only BRIEF_TYPES and leads."""

    def test_asset_in_captures_is_out(self) -> None:
        """An asset in captures/ is not in the result."""
        index = _make_index()
        index.upsert(_note("captures/asset.md", "Asset", type="asset"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert result == []

    def test_plain_note_in_captures_is_out(self) -> None:
        """A plain note in captures/ is not in the result."""
        index = _make_index()
        index.upsert(_note("captures/note.md", "Note", type="note"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert result == []

    def test_note_in_notes_leads_is_in(self) -> None:
        """A note in notes/leads/ is in the result."""
        index = _make_index()
        index.upsert(_note("notes/leads/lead1.md", "Lead One", type="note"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert len(result) == 1
        assert result[0]["type"] == "note"
        assert result[0]["rel"] == "notes/leads/lead1.md"

    def test_done_lead_is_out(self) -> None:
        """A done note in notes/leads/ is not in the result."""
        index = _make_index()
        index.upsert(
            _note("notes/leads/lead2.md", "Lead Done", type="note", status="done"), "body", 1.0
        )
        result = brief_notes(index.conn, [])
        assert result == []

    def test_note_in_notes_leads_old_is_out(self) -> None:
        """A note in notes/leads-old/ is not in the result."""
        index = _make_index()
        index.upsert(_note("notes/leads-old/old.md", "Old Lead", type="note"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert result == []


class TestBriefNotesFields:
    """Each entry has exactly the seven keys with correct values."""

    def test_each_entry_has_exactly_seven_keys(self) -> None:
        """Each entry has exactly the seven keys."""
        index = _make_index()
        index.upsert(_note("tasks/abc", "My Task", type="task"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert set(result[0].keys()) == {"rel", "type", "title", "area", "status", "due", "updated"}

    def test_area_empty_when_missing(self) -> None:
        """A note without an area gives '' for area."""
        index = _make_index()
        index.upsert(_note("tasks/abc", "My Task", type="task"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert result[0]["area"] == ""

    def test_area_set(self) -> None:
        """A note with an area has it set."""
        index = _make_index()
        index.upsert(_note("tasks/abc", "My Task", type="task", area="my-area"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert result[0]["area"] == "my-area"

    def test_due_and_updated_as_stored_or_none(self) -> None:
        """Due and updated are the stored texts or None."""
        index = _make_index()
        note = _note(
            "tasks/abc",
            "My Task",
            type="task",
            due="2024-01-15",
            updated="2024-01-10T08:00:00",
        )
        index.upsert(note, "body", 1.0)
        result = brief_notes(index.conn, [])
        assert result[0]["due"] == "2024-01-15"
        assert result[0]["updated"] == "2024-01-10T08:00:00"

    def test_no_body_in_repr(self) -> None:
        """The note's body text is nowhere in repr of the answer."""
        index = _make_index()
        index.upsert(_note("tasks/abc", "My Task", type="task"), "secret body text", 1.0)
        result = brief_notes(index.conn, [])
        body_repr = repr(result)
        assert "secret body text" not in body_repr


class TestBriefNotesHiddenAreas:
    """Hidden areas filtering."""

    def test_hidden_area_excluded(self) -> None:
        """A note in a hidden area is out and does not count toward the limit."""
        index = _make_index()
        index.upsert(_note("tasks/abc", "ABC", type="task", area="health"), "body", 1.0)
        index.upsert(_note("tasks/def", "DEF", type="task", area="home"), "body", 2.0)
        result = brief_notes(index.conn, ("health",))
        assert len(result) == 1
        assert result[0]["rel"] == "tasks/def"

    def test_without_area_hidden_areas_does_not_hide(self) -> None:
        """A note without an area is in even with hidden_areas."""
        index = _make_index()
        index.upsert(_note("tasks/abc", "ABC", type="task"), "body", 1.0)
        result = brief_notes(index.conn, ("health",))
        assert len(result) == 1
        assert result[0]["rel"] == "tasks/abc"


class TestBriefNotesTitleCutting:
    """Long titles are cut to LISTED_TITLE_MAX characters."""

    def test_long_title_cut_to_120(self) -> None:
        """A 5,000-character title comes back with 120."""
        index = _make_index()
        long_title = "x" * 5000
        index.upsert(_note("tasks/long", long_title, type="task"), "body", 1.0)
        result = brief_notes(index.conn, [])
        assert len(result[0]["title"]) == LISTED_TITLE_MAX
        assert result[0]["title"] == "x" * LISTED_TITLE_MAX


class TestBriefNotesLimit:
    """BRIEF_MAX limit."""

    def test_limit_with_patched_brief_max(self) -> None:
        """BRIEF_MAX patched to 2 with three notes gives two."""
        index = _make_index()
        index.upsert(_note("tasks/a", "A", type="task"), "body", 1.0)
        index.upsert(_note("tasks/b", "B", type="task"), "body", 2.0)
        index.upsert(_note("tasks/c", "C", type="task"), "body", 3.0)
        with patch("aiplatform.aivault.listings.BRIEF_MAX", 2):
            result = brief_notes(index.conn, [])
        assert len(result) == 2
        assert result[0]["rel"] == "tasks/a"
        assert result[1]["rel"] == "tasks/b"
