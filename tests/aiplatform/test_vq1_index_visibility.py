"""Tests for Index.search with hidden_areas filtering (spec vq1dt-index-visibility)."""

import sqlite3

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note


def _make_index():
    """Create an Index with an in-memory SQLite connection and migrate."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    return idx


def _make_note(rel, title, **kwargs):
    """Helper to create a Note with defaults."""
    return Note(
        rel=rel,
        cls=DataClass.INTERNAL,
        type="project",
        title=title,
        due=kwargs.get("due"),
        tasks=kwargs.get("tasks", ()),
        area=kwargs.get("area"),
    )


def test_default_search_includes_orphan_fts_row():
    """Default search (no hidden_areas) returns notes found in notes_fts even if orphan."""
    idx = _make_index()
    # Insert a normal note
    idx.upsert(
        _make_note(rel="projects/normal.md", title="Normal note"),
        body="This is a normal note about something.",
        mtime=1.0,
    )
    # Insert an orphan row in notes_fts only (no matching notes row)
    idx.conn.execute(
        "INSERT INTO notes_fts (rel, title, body) VALUES (?, ?, ?)",
        ("projects/orphan.md", "Orphan title", "Orphan body content here."),
    )
    results = idx.search("normal")
    assert len(results) == 1
    assert results[0].rel == "projects/normal.md"
    results = idx.search("orphan")
    assert len(results) == 1
    assert results[0].rel == "projects/orphan.md"


def test_empty_hidden_areas_preserves_ordinary_behavior():
    """hidden_areas=[] preserves ordinary behavior including orphans."""
    idx = _make_index()
    idx.upsert(
        _make_note(rel="projects/normal.md", title="Normal note"),
        body="This is a normal note about something.",
        mtime=1.0,
    )
    idx.conn.execute(
        "INSERT INTO notes_fts (rel, title, body) VALUES (?, ?, ?)",
        ("projects/orphan.md", "Orphan title", "Orphan body content here."),
    )
    results = idx.search("normal", hidden_areas=[])
    assert len(results) == 1
    assert results[0].rel == "projects/normal.md"
    results = idx.search("orphan", hidden_areas=[])
    assert len(results) == 1
    assert results[0].rel == "projects/orphan.md"


def test_hidden_area_excludes_note_but_includes_null_and_visible():
    """Nonempty hidden_areas excludes hidden note and orphan but includes NULL and visible."""
    idx = _make_index()
    # Visible note (area is None/NULL)
    idx.upsert(
        _make_note(rel="projects/null_area.md", title="Null area note"),
        body="This note has no area set at all.",
        mtime=1.0,
    )
    # Hidden note
    idx.upsert(
        _make_note(rel="projects/hidden.md", title="Hidden note", area="secret"),
        body="This note is in a hidden area.",
        mtime=2.0,
    )
    # Orphan in FTS only
    idx.conn.execute(
        "INSERT INTO notes_fts (rel, title, body) VALUES (?, ?, ?)",
        ("projects/orphan.md", "Orphan title", "Orphan body content here."),
    )
    # Normal visible note
    idx.upsert(
        _make_note(rel="projects/visible.md", title="Visible note", area="public"),
        body="This is a visible note in public area.",
        mtime=3.0,
    )
    # Search for "note" with hidden_areas=["secret"]
    results = idx.search("note", hidden_areas=["secret"])
    rels = {r.rel for r in results}
    # Should include: null_area (NULL area), visible (area=public)
    # Should exclude: hidden (area=secret), orphan (no notes row)
    assert "projects/null_area.md" in rels
    assert "projects/visible.md" in rels
    assert "projects/orphan.md" not in rels
    assert "projects/hidden.md" not in rels


def test_hidden_area_with_apostrophe_excludes_only_exact_area():
    """A hidden area containing an apostrophe excludes only that exact area."""
    idx = _make_index()
    idx.upsert(
        _make_note(rel="projects/apo1.md", title="Apostrophe note one", area="O'Brien"),
        body="This note is in area O'Brien.",
        mtime=1.0,
    )
    idx.upsert(
        _make_note(rel="projects/apo2.md", title="Apostrophe note two", area="Other"),
        body="This note is in area Other.",
        mtime=2.0,
    )
    idx.upsert(
        _make_note(rel="projects/apo3.md", title="No area note", area=None),
        body="This note has no area.",
        mtime=3.0,
    )
    results = idx.search("note", hidden_areas=["O'Brien"])
    rels = {r.rel for r in results}
    assert "projects/apo1.md" not in rels
    assert "projects/apo2.md" in rels
    assert "projects/apo3.md" in rels


def test_hidden_area_with_comma_excludes_only_exact_area():
    """A hidden area containing a comma excludes only that exact area."""
    idx = _make_index()
    idx.upsert(
        _make_note(
            rel="projects/comm1.md",
            title="Comma note one",
            area="alpha, beta",
        ),
        body="This note is in area alpha, beta.",
        mtime=1.0,
    )
    idx.upsert(
        _make_note(rel="projects/comm2.md", title="Comma note two", area="gamma"),
        body="This note is in area gamma.",
        mtime=2.0,
    )
    results = idx.search("note", hidden_areas=["alpha, beta"])
    rels = {r.rel for r in results}
    assert "projects/comm1.md" not in rels
    assert "projects/comm2.md" in rels


def test_hidden_area_with_sql_like_text_is_literal_bound():
    """A hidden area with SQL-like text is treated as a literal bound parameter."""
    idx = _make_index()
    idx.upsert(
        _make_note(
            rel="projects/sql1.md",
            title="SQL note one",
            area="'; DROP TABLE notes; --",
        ),
        body="This note has SQL-like area text.",
        mtime=1.0,
    )
    idx.upsert(
        _make_note(rel="projects/sql2.md", title="SQL note two", area="safe"),
        body="This note is safe.",
        mtime=2.0,
    )
    results = idx.search("note", hidden_areas=["'; DROP TABLE notes; --"])
    rels = {r.rel for r in results}
    assert "projects/sql1.md" not in rels
    assert "projects/sql2.md" in rels


def test_index_still_works_after_hidden_areas_filter():
    """The index still works correctly after a hidden_areas filter is applied."""
    idx = _make_index()
    idx.upsert(
        _make_note(rel="projects/a.md", title="Alpha note", area="hidden"),
        body="Alpha note body content here.",
        mtime=1.0,
    )
    idx.upsert(
        _make_note(rel="projects/b.md", title="Beta note", area="visible"),
        body="Beta note body content here.",
        mtime=2.0,
    )
    # Apply hidden_areas filter
    results = idx.search("note", hidden_areas=["hidden"])
    rels = {r.rel for r in results}
    assert "projects/a.md" not in rels
    assert "projects/b.md" in rels
    # Index should still work for default search
    results = idx.search("note")
    assert len(results) == 2
    rels = {r.rel for r in results}
    assert "projects/a.md" in rels
    assert "projects/b.md" in rels


def test_repeated_paths_across_tags_handled_strictly_by_rel():
    """Repeated paths across tags are handled strictly by rel."""
    idx = _make_index()
    # Insert same rel twice (upsert overwrites): first area1, then area2
    idx.upsert(
        _make_note(rel="projects/dup.md", title="Duplicate one", area="area1"),
        body="First version of duplicate.",
        mtime=1.0,
    )
    idx.upsert(
        _make_note(rel="projects/dup.md", title="Duplicate two", area="area2"),
        body="Second version of duplicate.",
        mtime=2.0,
    )
    # Only one row should exist in notes and notes_fts for this rel
    results = idx.search("duplicate")
    assert len(results) == 1
    assert results[0].rel == "projects/dup.md"
    # With hidden_areas filter: area is now "area2"
    # Filter by area1: area2 is not hidden, so included
    results = idx.search("duplicate", hidden_areas=["area1"])
    assert len(results) == 1
    assert results[0].rel == "projects/dup.md"
    # Filter by area2: area2 IS hidden, so excluded
    results = idx.search("duplicate", hidden_areas=["area2"])
    assert len(results) == 0
