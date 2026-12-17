"""Tests for Index.remove and Index.problem (spec v2 section 7.3)."""

import sqlite3
from datetime import date

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note, Task


def _make_index():
    """Create an Index with an in-memory SQLite connection and migrate."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    return idx


def _make_note(rel="projects/roof.md", title="Roof", **kwargs):
    """Build a default Note with optional overrides."""
    return Note(
        rel=rel,
        cls=DataClass.INTERNAL,
        type="project",
        title=title,
        due=date(2026, 12, 20),
        tasks=(Task("Call", False, 7),),
        **kwargs,
    )


def test_remove_deletes_note_tasks_fts_and_problem() -> None:
    """remove() deletes the note row, its tasks, its FTS row and its problem row."""
    idx = _make_index()
    note = _make_note()
    idx.upsert(note, "body text", 1.0)
    idx.problem(note.rel, "parse error")

    idx.remove(note.rel)

    assert idx.conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0
    assert idx.conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
    assert idx.conn.execute("SELECT COUNT(*) FROM notes_fts").fetchone()[0] == 0
    assert idx.conn.execute("SELECT COUNT(*) FROM problems").fetchone()[0] == 0


def test_remove_unknown_rel_does_nothing() -> None:
    """remove() on an unknown rel does nothing and raises nothing."""
    idx = _make_index()
    idx.remove("nonexistent.md")
    assert idx.conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0


def test_problem_drops_note_and_stores_message() -> None:
    """problem() drops an indexed note and stores the message."""
    idx = _make_index()
    note = _make_note()
    idx.upsert(note, "body text", 1.0)

    idx.problem(note.rel, "parse error")

    assert idx.conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0
    assert idx.conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
    assert idx.conn.execute("SELECT COUNT(*) FROM notes_fts").fetchone()[0] == 0
    row = idx.conn.execute("SELECT message FROM problems WHERE rel = ?", (note.rel,)).fetchone()
    assert row is not None
    assert row[0] == "parse error"


def test_problem_twice_keeps_newest_message() -> None:
    """problem() twice keeps one row with the newest message."""
    idx = _make_index()
    note = _make_note()
    idx.upsert(note, "body text", 1.0)

    idx.problem(note.rel, "first error")
    idx.problem(note.rel, "second error")

    rows = idx.conn.execute("SELECT COUNT(*) FROM problems").fetchone()[0]
    assert rows == 1
    row = idx.conn.execute("SELECT message FROM problems WHERE rel = ?", (note.rel,)).fetchone()
    assert row[0] == "second error"


def test_problem_message_capped_at_300() -> None:
    """A 1000-character message is stored cut to 300 characters."""
    idx = _make_index()
    note = _make_note()
    idx.upsert(note, "body text", 1.0)

    long_message = "x" * 1000
    idx.problem(note.rel, long_message)

    row = idx.conn.execute("SELECT message FROM problems WHERE rel = ?", (note.rel,)).fetchone()
    assert row[0] == "x" * 300


def test_other_notes_untouched_by_remove_and_problem() -> None:
    """Other notes are untouched by remove() and problem()."""
    idx = _make_index()
    note1 = _make_note(rel="projects/roof.md")
    note2 = _make_note(rel="projects/garden.md", title="Garden")
    idx.upsert(note1, "body 1", 1.0)
    idx.upsert(note2, "body 2", 2.0)

    idx.remove(note1.rel)
    idx.problem(note2.rel, "error")

    # note1 should be gone
    assert (
        idx.conn.execute("SELECT COUNT(*) FROM notes WHERE rel = ?", (note1.rel,)).fetchone()[0]
        == 0
    )
    # note2 should be gone (problem removes it too)
    assert (
        idx.conn.execute("SELECT COUNT(*) FROM notes WHERE rel = ?", (note2.rel,)).fetchone()[0]
        == 0
    )
    # But a third note should be untouched
    note3 = _make_note(rel="projects/kitchen.md", title="Kitchen")
    idx.upsert(note3, "body 3", 3.0)
    idx.remove(note1.rel)
    idx.problem(note2.rel, "another error")
    assert (
        idx.conn.execute("SELECT COUNT(*) FROM notes WHERE rel = ?", (note3.rel,)).fetchone()[0]
        == 1
    )
    assert (
        idx.conn.execute("SELECT title FROM notes WHERE rel = ?", (note3.rel,)).fetchone()[0]
        == "Kitchen"
    )
