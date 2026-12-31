"""Tests for brief_suggestions.suggestion_items."""

import pytest

from aiplatform.personal.brief import Item
from aiplatform.personal.brief_suggestions import BriefSuggestion, suggestion_items


def _s(id: str, title: str, state: str) -> BriefSuggestion:
    return BriefSuggestion(id=id, title=title, state=state)


# C1: Empty, one and many


def test_empty_rows_returns_empty():
    """Empty input yields empty tuple."""
    result = suggestion_items([], away=False)
    assert result == ()


def test_one_open_suggestion():
    """A single open suggestion produces one item."""
    rows = [_s("a1", "Fix the login", "open")]
    result = suggestion_items(rows, away=False)
    assert len(result) == 1
    assert result[0] == Item(
        title="Atlas suggests: Fix the login",
        when=None,
        ref="a1",
        domain="atlas",
    )


def test_many_suggestions_limited_to_six():
    """More than six open suggestions are capped at six."""
    rows = [_s(f"id{i}", f"Title {i}", "open") for i in range(10)]
    result = suggestion_items(rows, away=False)
    assert len(result) == 6
    assert result[5].ref == "id5"


# C3: Duplicates (same id twice, same title for two records)


def test_newest_wins_when_duplicate_id():
    """First appearance of an ID decides eligibility even if not open."""
    rows = [
        _s("x1", "New title", "asked"),
        _s("x1", "Old title", "open"),
    ]
    result = suggestion_items(rows, away=False)
    assert result == ()


def test_distinct_ids_with_identical_titles_preserved():
    """Different ids with the same title are both included."""
    rows = [
        _s("a1", "Same title", "open"),
        _s("a2", "Same title", "open"),
    ]
    result = suggestion_items(rows, away=False)
    assert len(result) == 2
    assert result[0].ref == "a1"
    assert result[1].ref == "a2"


# C5: A bad entry among good ones is skipped


def test_dropped_and_done_rows_excluded():
    """Non-open states are excluded."""
    rows = [
        _s("d1", "Done thing", "done"),
        _s("d2", "Dropped thing", "dropped"),
        _s("d3", "Asked thing", "asked"),
        _s("d4", "Later thing", "later"),
        _s("d5", "Never thing", "never"),
        _s("d6", "Open thing", "open"),
    ]
    result = suggestion_items(rows, away=False)
    assert len(result) == 1
    assert result[0].ref == "d6"


def test_blank_id_raises():
    """A blank id raises ValueError."""
    with pytest.raises(ValueError, match="blank"):
        suggestion_items([_s("", "Title", "open")], away=False)


def test_blank_trimmed_title_raises():
    """A blank (whitespace-only) title raises ValueError."""
    with pytest.raises(ValueError, match="blank"):
        suggestion_items([_s("x1", "   ", "open")], away=False)


def test_trimmed_title_used():
    """Leading/trailing whitespace is stripped from the title."""
    rows = [_s("t1", "  spaced  ", "open")]
    result = suggestion_items(rows, away=False)
    assert result[0].title == "Atlas suggests: spaced"


# C4: A limit or keep boundary


def test_oldest_seventh_excluded():
    """Exactly seven open suggestions returns six, dropping the last."""
    rows = [_s(f"s{i}", f"Suggestion {i}", "open") for i in range(7)]
    result = suggestion_items(rows, away=False)
    assert len(result) == 6


# One-shot generator


def test_one_shot_generator():
    """A generator is consumed in a single pass."""

    def gen():
        yield _s("g1", "Gen item", "open")
        yield _s("g2", "Gen item 2", "open")

    result = suggestion_items(gen(), away=False)
    assert len(result) == 2


# Away mode


def test_away_mode_returns_empty():
    """Away mode returns empty without reading rows."""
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
    assert consumed == [], "away mode must not consume rows"


def test_away_mode_with_empty():
    """Away mode with empty input returns empty."""
    assert suggestion_items([], away=True) == ()


# Every field on the returned Item


def test_item_fields_are_correct():
    """Every field on the returned Item matches the spec."""
    rows = [_s("f1", "Field test", "open")]
    result = suggestion_items(rows, away=False)
    item = result[0]
    assert isinstance(item, Item)
    assert item.title == "Atlas suggests: Field test"
    assert item.when is None
    assert item.ref == "f1"
    assert item.domain == "atlas"
