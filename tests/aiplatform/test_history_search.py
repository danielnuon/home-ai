"""HistoryIndex.search: ranking, filters, limit and excerpts."""

import sqlite3

from aiplatform.history.index import EXCERPTS, HistoryIndex


def _index() -> HistoryIndex:
    return HistoryIndex(sqlite3.connect(":memory:", isolation_level=None))


def _thread(tid: str, lead: str, last: str, title: str = "t") -> dict:
    return {
        "id": tid,
        "title": title,
        "lead": lead,
        "state": "resolved",
        "created": last,
        "last_activity": last,
        "temporary": False,
        "data_class": "internal",
        "outcome": "done",
        "summary": "s",
    }


def _turns(*texts: str) -> list[dict]:
    return [{"id": f"u{i}", "author": "owner", "text": t} for i, t in enumerate(texts)]


def _seed() -> HistoryIndex:
    ix = _index()
    ix.index_thread(
        _thread("TH-1", "custodian", "2026-10-03T10:00:00+00:00"), _turns("oil change booked")
    )
    ix.index_thread(
        _thread("TH-2", "atlas", "2026-11-05T10:00:00+00:00"),
        _turns("oil oil oil change change", "oil filter", "oil price", "oil again", "more oil"),
    )
    ix.index_thread(_thread("TH-3", "atlas", "2026-12-01T10:00:00+00:00"), _turns("tyre rotation"))
    return ix


def test_every_word_must_match_and_best_thread_comes_first() -> None:
    """Every word must match and best thread comes first."""
    ix = _seed()
    hits = ix.search("oil change")
    assert [h.thread_id for h in hits] == ["TH-2", "TH-1"]
    assert ix.search("oil tyre") == []
    assert ix.search("   ") == []


def test_ties_break_by_newer_last_activity() -> None:
    """Ties break by newer last activity."""
    ix = _index()
    for tid, day in (("TH-A", "2026-01-01"), ("TH-B", "2026-02-01")):
        ix.index_thread(_thread(tid, "atlas", day + "T00:00:00+00:00"), _turns("same words"))
    assert [h.thread_id for h in ix.search("same")] == ["TH-B", "TH-A"]


def test_filters_apply_before_limit() -> None:
    """Filters apply before limit."""
    ix = _seed()
    assert [h.thread_id for h in ix.search("oil", lead="custodian", limit=1)] == ["TH-1"]
    assert [h.thread_id for h in ix.search("oil", since="2026-11-05")] == ["TH-2"]
    assert [h.thread_id for h in ix.search("oil", until="2026-10-03T23:59:00+00:00")] == ["TH-1"]
    assert len(ix.search("oil", limit=0)) == 1


def test_excerpts_mark_the_match_and_are_capped() -> None:
    """Excerpts mark the match and are capped."""
    hits = _seed().search("oil", lead="atlas")
    assert len(hits[0].excerpts) == EXCERPTS
    assert all("[oil]" in e.text for e in hits[0].excerpts)
    assert hits[0].title == "t"
    assert hits[0].closing_summary == "s"


def test_rank_beats_recency() -> None:
    """Rank beats recency."""
    ix = _index()
    ix.index_thread(
        _thread("TH-OLD", "atlas", "2026-01-01T00:00:00+00:00"), _turns("gasket gasket gasket")
    )
    ix.index_thread(
        _thread("TH-NEW", "atlas", "2026-06-01T00:00:00+00:00"),
        _turns("the gasket was one of many parts we talked about on the long call today"),
    )
    assert [h.thread_id for h in ix.search("gasket")] == ["TH-OLD", "TH-NEW"]
