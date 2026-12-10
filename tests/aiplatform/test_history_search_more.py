"""More tests for searching past threads."""

import sqlite3

from aiplatform.history.index import HistoryIndex


def _index() -> HistoryIndex:
    return HistoryIndex(sqlite3.connect(":memory:", isolation_level=None))


def _thread(tid: str = "TH-1", **over) -> dict:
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


_TURNS = [
    {"id": "u1", "author": "owner", "text": "Book an oil change"},
    {"id": "u2", "author": "lead", "text": "Booked for Tuesday."},
    {"id": "u3", "author": "tool", "text": "calendar.create ok"},
    {"id": "u4", "author": "owner", "text": "   "},
]


def _entries(ix: HistoryIndex, tid: str = "TH-1") -> list[tuple]:
    return ix.conn.execute(
        "SELECT turn_id, author, text FROM entries WHERE thread_id = ? ORDER BY turn_id", (tid,)
    ).fetchall()


def test_ranking_higher_frequency_ranks_first() -> None:
    """C2: a thread with 'oil oil oil change' ranks before one with oil among 40 other words."""
    ix = _index()
    t1 = _thread("TH-1")
    ix.index_thread(t1, [{"id": "u1", "author": "owner", "text": "oil oil oil change"}])

    words = " ".join(f"word{i}" for i in range(40)) + " oil"
    t2_thread = _thread("TH-2", title="40 words")
    ix.index_thread(t2_thread, [{"id": "u1", "author": "owner", "text": words}])

    hits = ix.search("oil")
    assert len(hits) == 2
    assert hits[0].thread_id == "TH-1"
    assert hits[1].thread_id == "TH-2"


def test_ties_newer_last_activity_first() -> None:
    """C4: two threads with identical turns rank the newer last_activity first."""
    ix = _index()
    t1 = _thread("TH-1", last_activity="2026-10-01T10:00:00+00:00")
    ix.index_thread(t1, _TURNS)

    t2 = _thread("TH-2", last_activity="2026-10-03T10:00:00+00:00")
    ix.index_thread(t2, _TURNS)

    hits = ix.search("oil")
    assert len(hits) == 2
    assert hits[0].thread_id == "TH-2"
    assert hits[1].thread_id == "TH-1"


def test_since_and_until_filtering() -> None:
    """D10, D12: since='2026-10-03' keeps 2026-10-03T23:59 and drops 2026-10-02T23:59."""
    ix = _index()
    t1 = _thread("TH-1", last_activity="2026-10-03T23:59:00+00:00")
    ix.index_thread(t1, _TURNS)

    t2 = _thread("TH-2", last_activity="2026-10-02T23:59:00+00:00")
    ix.index_thread(t2, _TURNS)

    hits_since = ix.search("oil", since="2026-10-03")
    assert len(hits_since) == 1
    assert hits_since[0].thread_id == "TH-1"

    # until uses date comparison on last_activity[:10]; both threads have dates <= 2026-10-03
    hits_until = ix.search("oil", until="2026-10-03T00:00:00+00:00")
    assert len(hits_until) == 2


def test_limit_behavior() -> None:
    """T3: limit=1 gives one hit; limit=0 gives one; with 12 threads limit=50 gives 10."""
    ix = _index()
    for i in range(12):
        t = _thread(f"TH-{i:02d}")
        ix.index_thread(t, _TURNS)

    hits1 = ix.search("oil", limit=1)
    assert len(hits1) == 1

    hits0 = ix.search("oil", limit=0)
    assert len(hits0) == 1

    hits50 = ix.search("oil", limit=50)
    assert len(hits50) == 10


def test_excerpts_limited_to_three() -> None:
    """A thread with five matching messages has three excerpts."""
    ix = _index()
    t = _thread("TH-1")
    turns = [
        {"id": "u1", "author": "owner", "text": "oil change needed"},
        {"id": "u2", "author": "owner", "text": "oil leak found"},
        {"id": "u3", "author": "owner", "text": "oil filter replaced"},
        {"id": "u4", "author": "owner", "text": "oil level checked"},
        {"id": "u5", "author": "owner", "text": "oil drain done"},
    ]
    ix.index_thread(t, turns)

    hits = ix.search("oil")
    assert len(hits) == 1
    assert len(hits[0].excerpts) == 3


def test_fts5_syntax_queries_never_raise() -> None:
    """Queries with FTS5 syntax ('oil NEAR(change)', 'title:oil', '"oil') never raise."""
    ix = _index()
    t = _thread("TH-1")
    ix.index_thread(t, _TURNS)

    for query in ("oil NEAR(change)", "title:oil", '"oil'):
        result = ix.search(query)
        assert isinstance(result, list)
