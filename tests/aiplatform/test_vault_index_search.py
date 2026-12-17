"""Tests for Index.search (spec v2 section 7.3)."""

import sqlite3
from datetime import date

from hypothesis import given
from hypothesis import strategies as st

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note, Task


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
    )


def _index_three_notes(idx):
    """Index three notes: Roof repair, Car service, Tax return."""
    idx.upsert(
        _make_note(
            rel="projects/roof.md",
            title="Roof repair",
            due=date(2026, 12, 20),
            tasks=(Task("Call", False, 7),),
        ),
        body="The roofer quote came in high. Need a roofer to fix the roof. The roofer said wait.",
        mtime=1.0,
    )
    idx.upsert(
        _make_note(
            rel="projects/car.md",
            title="Car service",
            due=date(2026, 11, 15),
            tasks=(),
        ),
        body="Oil change due. Schedule an oil change for the car.",
        mtime=2.0,
    )
    idx.upsert(
        _make_note(
            rel="projects/tax.md",
            title="Tax return",
            due=date(2027, 4, 15),
            tasks=(),
        ),
        body="Gather receipts for the tax return. File the tax return by April.",
        mtime=3.0,
    )


def test_search_roofer_returns_one_hit() -> None:
    """search('roofer') returns one Hit with rel, title, and snippet holding '[roofer]'."""
    idx = _make_index()
    _index_three_notes(idx)
    results = idx.search("roofer")
    assert len(results) == 1
    assert results[0].rel == "projects/roof.md"
    assert results[0].title == "Roof repair"
    assert "[roofer]" in results[0].snippet


def test_search_or_and_special_syntax_never_raise() -> None:
    """Special FTS5 syntax never raises; "roof OR car" finds nothing."""
    idx = _make_index()
    _index_three_notes(idx)
    # These should never raise
    idx.search("roof OR car")
    idx.search('"')
    idx.search("NEAR(a b)")
    idx.search("a*")
    idx.search("title:x")
    # 'roof OR car' finds nothing because all terms must match
    results = idx.search("roof OR car")
    assert len(results) == 0


def test_search_empty_and_punctuation_returns_empty() -> None:
    """search('') and search('!!! ???') return []."""
    idx = _make_index()
    _index_three_notes(idx)
    assert idx.search("") == []
    assert idx.search("!!! ???") == []


def test_search_more_than_eight_terms() -> None:
    """More than 8 terms: only the first 8 are used."""
    idx = _make_index()
    _index_three_notes(idx)
    # 9th term matches nothing, but first 8 terms match the roof note
    long_query = "roof repair roofer fix the roof wait fix the"
    results = idx.search(long_query)
    assert len(results) == 1
    assert results[0].title == "Roof repair"


def test_search_limit_clamping() -> None:
    """limit=0 gives at most 1 result; limit=1000 at most 50."""
    idx = _make_index()
    _index_three_notes(idx)
    # limit=0 -> clamped to 1
    results = idx.search("roof", limit=0)
    assert len(results) <= 1
    # limit=1000 -> clamped to MAX_RESULTS (50)
    results = idx.search("roof", limit=1000)
    assert len(results) <= 50


def test_search_ranking_by_frequency() -> None:
    """Two matches: note with term 3 times ranks above one with term once."""
    idx = _make_index()
    # Note A mentions "roof" 3 times
    idx.upsert(
        _make_note(
            rel="projects/a.md",
            title="A roof roof roof",
            due=None,
            tasks=(),
        ),
        body="roof roof roof",
        mtime=1.0,
    )
    # Note B mentions "roof" 1 time
    idx.upsert(
        _make_note(
            rel="projects/b.md",
            title="B roof",
            due=None,
            tasks=(),
        ),
        body="roof",
        mtime=2.0,
    )
    results = idx.search("roof")
    assert len(results) == 2
    assert results[0].title == "A roof roof roof"
    assert results[1].title == "B roof"


@given(st.text(max_size=100))
def test_search_never_raises(query: str) -> None:
    """Hypothesis: search never raises for any text input."""
    idx = _make_index()
    _index_three_notes(idx)
    idx.search(query)


def test_search_keeps_only_first_terms() -> None:
    """Terms past MAX_QUERY_TERMS are dropped, so a ninth non-matching term is ignored."""
    idx = _make_index()
    _index_three_notes(idx)
    query = " ".join(["roof"] * 8 + ["nomatchword"])
    assert [h.rel for h in idx.search(query)] == ["projects/roof.md"]


def test_search_limit_is_clamped() -> None:
    """Limit 0 still returns one hit; a huge limit returns at most MAX_RESULTS."""
    idx = _make_index()
    for i in range(60):
        idx.upsert(_make_note(rel=f"projects/n{i}.md", title=f"Shared {i}"), body="x", mtime=1.0)
    assert len(idx.search("shared", limit=0)) == 1
    assert len(idx.search("shared", limit=1000)) == 50
