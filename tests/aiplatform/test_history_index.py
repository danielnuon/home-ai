"""Tests for the history index: index_thread, remove, and fts_query."""

import sqlite3

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.history.index import HistoryIndex, fts_query


def index() -> HistoryIndex:
    """Return an in-memory HistoryIndex."""
    return HistoryIndex(sqlite3.connect(":memory:", isolation_level=None))


def thread(tid: str = "TH-1", **over) -> dict:
    """Return a default thread dict, overridden by *over*."""
    return {
        "id": tid,
        "title": "Book an oil change",
        "lead": "custodian",
        "state": "resolved",
        "created": "2026-10-03T09:00:00+00:00",
        "last_activity": "2026-10-03T10:00:00+00:00",
        "temporary": False,
        "data_class": "internal",
        "outcome": "done",
        "summary": "Booked for Tuesday at 9.",
    } | over


TURNS = [
    {"id": "u1", "author": "owner", "text": "Book an oil change"},
    {"id": "u2", "author": "lead", "text": "Booked for Tuesday."},
    {"id": "u3", "author": "tool", "text": "calendar.create ok"},
    {"id": "u4", "author": "owner", "text": "   "},
]


def entries(ix: HistoryIndex, tid: str = "TH-1") -> list[tuple]:
    """Return entries rows for *tid* ordered by turn_id."""
    return ix.conn.execute(
        "SELECT turn_id, author, text FROM entries WHERE thread_id = ? ORDER BY turn_id",
        (tid,),
    ).fetchall()


def test_index_thread_returns_count_and_indexes_turns():
    """Test 1: index_thread returns 3 and indexes u1, u2, summary."""
    ix = index()
    count = ix.index_thread(thread(), TURNS)
    assert count == 3
    rows = entries(ix)
    turn_ids = [r[0] for r in rows]
    assert "u1" in turn_ids
    assert "u2" in turn_ids
    assert "summary" in turn_ids
    assert "u3" not in turn_ids
    assert "u4" not in turn_ids


def test_threads_row_has_fields():
    """Test 2: the threads row has title, lead, state, dates, closing_summary."""
    ix = index()
    ix.index_thread(thread(), TURNS)
    row = ix.conn.execute("SELECT * FROM threads WHERE id = ?", ("TH-1",)).fetchone()
    assert row["title"] == "Book an oil change"
    assert row["lead"] == "custodian"
    assert row["state"] == "resolved"
    assert row["created"] == "2026-10-03T09:00:00+00:00"
    assert row["last_activity"] == "2026-10-03T10:00:00+00:00"
    assert row["closing_summary"] == "Booked for Tuesday at 9."


def test_reindexing_replaces_entries():
    """Test 3: re-indexing with fewer turns replaces old rows."""
    ix = index()
    ix.index_thread(thread(), TURNS)
    count = ix.index_thread(thread(), [TURNS[0]])
    assert count == 2
    rows = entries(ix)
    turn_ids = [r[0] for r in rows]
    assert "u1" in turn_ids
    assert "summary" in turn_ids
    assert "u2" not in turn_ids


def test_summary_none_or_empty_adds_no_summary_row():
    """Test 4: summary=None and summary="" add no summary row."""
    ix = index()
    count = ix.index_thread(thread(summary=None), TURNS)
    assert count == 2
    rows = entries(ix)
    turn_ids = [r[0] for r in rows]
    assert "summary" not in turn_ids

    ix2 = index()
    count2 = ix2.index_thread(thread(summary=""), TURNS)
    assert count2 == 2
    rows2 = entries(ix2)
    turn_ids2 = [r[0] for r in rows2]
    assert "summary" not in turn_ids2


def test_temporary_thread_returns_zero():
    """Test 5a: temporary=True returns 0 and leaves no rows."""
    ix = index()
    count = ix.index_thread(thread(temporary=True), TURNS)
    assert count == 0
    assert ix.conn.execute("SELECT * FROM threads").fetchone() is None
    assert ix.conn.execute("SELECT * FROM entries").fetchone() is None


def test_restricted_data_class_returns_zero():
    """Test 5b: data_class='restricted' returns 0 and leaves no rows."""
    ix = index()
    count = ix.index_thread(thread(data_class="restricted"), TURNS)
    assert count == 0
    assert ix.conn.execute("SELECT * FROM threads").fetchone() is None
    assert ix.conn.execute("SELECT * FROM entries").fetchone() is None


def test_temporary_after_indexing_removes():
    """Test 5c: making a previously indexed thread temporary removes it."""
    ix = index()
    ix.index_thread(thread(), TURNS)
    count = ix.index_thread(thread(temporary=True), TURNS)
    assert count == 0
    assert ix.conn.execute("SELECT * FROM threads").fetchone() is None
    assert ix.conn.execute("SELECT * FROM entries").fetchone() is None


def test_title_none_and_empty_store_id_as_title():
    """Test 6: title None and '' store the id as title."""
    ix = index()
    ix.index_thread(thread(title=None), TURNS)
    row = ix.conn.execute("SELECT title FROM threads WHERE id = ?", ("TH-1",)).fetchone()
    assert row["title"] == "TH-1"

    ix2 = index()
    ix2.index_thread(thread(title=""), TURNS)
    row2 = ix2.conn.execute("SELECT title FROM threads WHERE id = ?", ("TH-1",)).fetchone()
    assert row2["title"] == "TH-1"


def test_remove_drops_rows():
    """Test 7a: remove drops both tables' rows."""
    ix = index()
    ix.index_thread(thread(), TURNS)
    ix.remove("TH-1")
    assert ix.conn.execute("SELECT * FROM threads").fetchone() is None
    assert ix.conn.execute("SELECT * FROM entries").fetchone() is None


def test_remove_unknown_id_raises_nothing():
    """Test 7b: remove on unknown id raises nothing."""
    ix = index()
    ix.remove("nope")


def test_two_threads_independent():
    """Test 8: two threads are independent."""
    ix = index()
    t1 = thread(tid="TH-1")
    t2 = thread(tid="TH-2", title="Different thread")
    ix.index_thread(t1, TURNS)
    ix.index_thread(t2, TURNS)
    assert len(entries(ix, "TH-1")) == 3
    assert len(entries(ix, "TH-2")) == 3
    ix.remove("TH-1")
    assert ix.conn.execute("SELECT * FROM threads WHERE id = ?", ("TH-1",)).fetchone() is None
    assert len(entries(ix, "TH-2")) == 3


def test_fts_query_basic():
    """Test 9a: fts_query basic cases."""
    assert fts_query("oil change") == '"oil" "change"'
    assert fts_query('a"b') == '"a""b"'
    assert fts_query("  ") is None
    assert fts_query("!!") is None
    assert fts_query('"') is None


def test_fts_query_max_terms():
    """Test 9b: 20 words keep 12."""
    words = " ".join(f"word{i}" for i in range(20))
    result = fts_query(words)
    terms = result.split()
    assert len(terms) == 12


def test_fts_query_match_never_raises():
    """Test 9c: fts_query result used in MATCH never raises."""
    ix = index()
    ix.index_thread(thread(), TURNS)
    for text in ["oil change", "booked", "Tuesday", "nonexistent", "!!", '"', "  "]:
        q = fts_query(text)
        if q is not None:
            ix.conn.execute("SELECT count(*) FROM entries WHERE entries MATCH ?", (q,))


@settings(max_examples=200)
@given(st.text(max_size=80, alphabet=st.characters(blacklist_categories=("Cs",))))
def test_fts_query_hypothesis(text: str) -> None:
    """Test 10: hypothesis - fts_query never raises sqlite3.OperationalError."""
    ix = index()
    ix.index_thread(thread(), TURNS)
    q = fts_query(text)
    if q is not None:
        # Review: the agent's version suppressed OperationalError, which tested nothing.
        ix.conn.execute("SELECT count(*) FROM entries WHERE entries MATCH ?", (q,))
