"""Tests for Index.upsert (spec v2 §7.3)."""

import sqlite3
from datetime import date

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note, Task


def test_upsert_inserts_note_row():
    """After upsert, SELECT * FROM notes has one row with every field."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    note = Note(
        rel="projects/roof.md",
        cls=DataClass.INTERNAL,
        type="project",
        title="Roof",
        due=date(2026, 12, 20),
        lead_days=7,
        priority=3,
        tasks=(Task("Call", False, 7),),
    )
    idx.upsert(note, "Fix the roof with a roofer.", 1700000000.0)
    rows = conn.execute("SELECT * FROM notes").fetchall()
    assert len(rows) == 1
    row = rows[0]
    assert row[0] == "projects/roof.md"  # rel
    assert row[1] == "project"  # type
    assert row[2] == "Roof"  # title
    assert row[3] is None  # area
    assert row[4] is None  # status
    assert row[5] == "2026-12-20"  # due
    assert row[6] is None  # next_action
    assert row[7] == 7  # lead_days
    assert row[8] == 3  # priority
    assert row[9] is None  # updated
    assert row[10] == 1700000000.0  # mtime
    assert row[11] == "Fix the roof with a roofer."  # body
    assert row[12] == ""  # digest


def test_upsert_inserts_tasks():
    """Its tasks are in tasks with done 0/1 and their lines."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    note = Note(
        rel="projects/roof.md",
        cls=DataClass.INTERNAL,
        type="project",
        title="Roof",
        tasks=(Task("Call", False, 7), Task("Buy", True, 12)),
    )
    idx.upsert(note, "Fix the roof.", 1700000000.0)
    rows = conn.execute("SELECT rel, line, text, done FROM tasks ORDER BY line").fetchall()
    assert len(rows) == 2
    assert rows[0] == ("projects/roof.md", 7, "Call", 0)
    assert rows[1] == ("projects/roof.md", 12, "Buy", 1)


def test_upsert_replaces_row_and_tasks():
    """Upserting the same rel again with different tasks replaces the row and the tasks."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    note1 = Note(
        rel="projects/roof.md",
        cls=DataClass.INTERNAL,
        type="project",
        title="Roof",
        tasks=(Task("Call", False, 7), Task("Buy", True, 12)),
    )
    idx.upsert(note1, "Fix the roof.", 1700000000.0)
    note2 = Note(
        rel="projects/roof.md",
        cls=DataClass.INTERNAL,
        type="project",
        title="Roof",
        tasks=(Task("Paint", True, 3),),
    )
    idx.upsert(note2, "Paint the roof.", 1700000001.0)
    rows = conn.execute("SELECT * FROM notes").fetchall()
    assert len(rows) == 1
    assert rows[0][11] == "Paint the roof."
    task_rows = conn.execute("SELECT * FROM tasks ORDER BY line").fetchall()
    assert len(task_rows) == 1
    assert task_rows[0] == ("projects/roof.md", 3, "Paint", 1)
    fts_rows = conn.execute("SELECT * FROM notes_fts").fetchall()
    assert len(fts_rows) == 1


def test_upsert_deletes_problem():
    """A row in problems for that rel is deleted by upsert."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    conn.execute(
        "INSERT INTO problems (rel, message) VALUES (?, ?)",
        ("projects/roof.md", "parse error"),
    )
    assert conn.execute("SELECT * FROM problems").fetchone() is not None
    note = Note(
        rel="projects/roof.md",
        cls=DataClass.INTERNAL,
        type="project",
        title="Roof",
    )
    idx.upsert(note, "Fixed.", 1700000000.0)
    assert conn.execute("SELECT * FROM problems").fetchall() == []


def test_upsert_fts_search():
    """SELECT rel FROM notes_fts WHERE notes_fts MATCH finds a note whose body says roofer."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    note = Note(
        rel="projects/roof.md",
        cls=DataClass.INTERNAL,
        type="project",
        title="Roof",
    )
    idx.upsert(note, "Call a roofer for the roof.", 1700000000.0)
    rows = conn.execute(
        "SELECT rel FROM notes_fts WHERE notes_fts MATCH ?", ('"roofer"',)
    ).fetchall()
    assert len(rows) == 1
    assert rows[0][0] == "projects/roof.md"


def test_upsert_rollback_on_task_integrity_error():
    """If task insert fails, the call raises IntegrityError and the earlier copy is unchanged."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    note1 = Note(
        rel="projects/roof.md",
        cls=DataClass.INTERNAL,
        type="project",
        title="Roof",
        tasks=(Task("Call", False, 7),),
    )
    idx.upsert(note1, "First body.", 1700000000.0)
    note2 = Note(
        rel="projects/roof.md",
        cls=DataClass.INTERNAL,
        type="project",
        title="Roof",
        tasks=(Task("Call", False, 7), Task("Call", True, 7)),
    )
    try:
        idx.upsert(note2, "Second body.", 1700000001.0)
        raise AssertionError("Expected IntegrityError")
    except sqlite3.IntegrityError:
        pass
    rows = conn.execute("SELECT body FROM notes WHERE rel = ?", ("projects/roof.md",)).fetchall()
    assert len(rows) == 1
    assert rows[0][0] == "First body."
