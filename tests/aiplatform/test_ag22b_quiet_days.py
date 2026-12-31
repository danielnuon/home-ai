"""Tests for quiet/dismissed suggestions staying out of the brief."""

from aiplatform.personal.brief import Item
from aiplatform.personal.brief_suggestions import BriefSuggestion, suggestion_items


def _s(id: str, title: str, state: str) -> BriefSuggestion:
    return BriefSuggestion(id=id, title=title, state=state)


# Quiet/dismissed states block stale open duplicates


def test_dismissed_id_blocks_later_open_duplicate():
    """A dismissed suggestion blocks a later open entry with the same id."""
    rows = [
        _s("q1", "Dismissed first", "dismissed"),
        _s("q1", "Open second", "open"),
    ]
    result = suggestion_items(rows, away=False)
    assert result == ()


def test_asked_id_blocks_later_open_duplicate():
    """An 'asked' suggestion blocks a later open entry with the same id."""
    rows = [
        _s("q2", "Asked first", "asked"),
        _s("q2", "Open second", "open"),
    ]
    result = suggestion_items(rows, away=False)
    assert result == ()


def test_three_quiet_updates_hide_stale_opens():
    """Three quiet/dismissed/asked updates hide their stale open duplicates."""
    rows = [
        _s("q3a", "Quiet update", "quiet"),
        _s("q3a", "Stale open", "open"),
        _s("q3b", "Dismissed update", "dismissed"),
        _s("q3b", "Stale open", "open"),
        _s("q3c", "Asked update", "asked"),
        _s("q3c", "Stale open", "open"),
    ]
    result = suggestion_items(rows, away=False)
    assert result == ()


# Distinct IDs with same title preserved


def test_same_title_distinct_ids_both_included():
    """Two new entries with the same title and distinct IDs both appear."""
    rows = [
        _s("dt1", "Same title", "open"),
        _s("dt2", "Same title", "open"),
    ]
    result = suggestion_items(rows, away=False)
    assert len(result) == 2
    assert result[0] == Item(
        title="Atlas suggests: Same title",
        when=None,
        ref="dt1",
        domain="atlas",
    )
    assert result[1] == Item(
        title="Atlas suggests: Same title",
        when=None,
        ref="dt2",
        domain="atlas",
    )


# Exact Item tuples: order, domain, ref, when


def test_order_matches_input_order():
    """Items appear in the same order as the input rows."""
    rows = [
        _s("o1", "First", "open"),
        _s("o2", "Second", "open"),
        _s("o3", "Third", "open"),
    ]
    result = suggestion_items(rows, away=False)
    assert result == (
        Item(title="Atlas suggests: First", when=None, ref="o1", domain="atlas"),
        Item(title="Atlas suggests: Second", when=None, ref="o2", domain="atlas"),
        Item(title="Atlas suggests: Third", when=None, ref="o3", domain="atlas"),
    )


def test_exact_item_tuple_fields():
    """Every field on each Item tuple entry is verified."""
    rows = [
        _s("f1", "Field check", "open"),
    ]
    result = suggestion_items(rows, away=False)
    assert len(result) == 1
    item = result[0]
    assert item.title == "Atlas suggests: Field check"
    assert item.when is None
    assert item.ref == "f1"
    assert item.domain == "atlas"


# No mutation of given rows


def test_input_rows_not_mutated():
    """The caller's list of BriefSuggestion objects is not mutated."""
    rows = [
        _s("m1", "Original", "open"),
        _s("m2", "Original", "open"),
    ]
    original_ids = [r.id for r in rows]
    original_titles = [r.title for r in rows]
    original_states = [r.state for r in rows]

    suggestion_items(rows, away=False)

    assert [r.id for r in rows] == original_ids
    assert [r.title for r in rows] == original_titles
    assert [r.state for r in rows] == original_states


# Zero consumption while away


def test_zero_consumption_away():
    """Away mode must not consume any rows from the generator."""
    consumed = []

    def counting_gen():
        for s in [
            _s("a1", "Title", "open"),
            _s("a2", "Title2", "open"),
        ]:
            consumed.append(s.id)
            yield s

    result = suggestion_items(counting_gen(), away=True)
    assert result == ()
    assert consumed == []


# Once-only generator with seventh-row guard


def test_seventh_row_not_consumed():
    """The sixth limit stops iteration so the seventh row is never consumed."""
    guard_raised = False

    def guarded_gen():
        nonlocal guard_raised
        open_rows = [
            _s("g1", "One", "open"),
            _s("g2", "Two", "open"),
            _s("g3", "Three", "open"),
            _s("g4", "Four", "open"),
            _s("g5", "Five", "open"),
            _s("g6", "Six", "open"),
            _s("g7", "Seven", "open"),
        ]
        for idx, s in enumerate(open_rows):
            if idx >= 6:
                guard_raised = True
                raise ValueError("seventh row consumed after limit reached")
            yield s

    result = suggestion_items(guarded_gen(), away=False)
    assert len(result) == 6
    assert not guard_raised


def test_seventh_row_not_consumed_when_deduped():
    """If the seventh row is a duplicate id it is not consumed."""
    consumed_ids = []

    def dedup_gen():
        for s in [
            _s("d1", "One", "open"),
            _s("d2", "Two", "open"),
            _s("d3", "Three", "open"),
            _s("d4", "Four", "open"),
            _s("d5", "Five", "open"),
            _s("d6", "Six", "open"),
            _s("d1", "Dup of first", "open"),
        ]:
            consumed_ids.append(s.id)
            yield s

    result = suggestion_items(dedup_gen(), away=False)
    assert len(result) == 6
    # The seventh row (d1 duplicate) should not be consumed
    assert consumed_ids == ["d1", "d2", "d3", "d4", "d5", "d6"]


def test_seventh_row_not_consumed_when_quiet():
    """If the seventh row is quiet it is not consumed."""
    consumed_ids = []

    def quiet_gen():
        for s in [
            _s("q1", "One", "open"),
            _s("q2", "Two", "open"),
            _s("q3", "Three", "open"),
            _s("q4", "Four", "open"),
            _s("q5", "Five", "open"),
            _s("q6", "Six", "open"),
            _s("q7", "Quiet", "dismissed"),
        ]:
            consumed_ids.append(s.id)
            yield s

    result = suggestion_items(quiet_gen(), away=False)
    assert len(result) == 6
    assert consumed_ids == ["q1", "q2", "q3", "q4", "q5", "q6"]
