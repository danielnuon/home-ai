"""Tests for guide_context guide_context function."""

import pytest

from aiplatform.jobs.guide_context import guide_context


def test_empty_hits_returns_empty_string() -> None:
    """Empty hits returns empty string."""
    assert guide_context([], 100) == ""


def test_exactly_enough_including_separator() -> None:
    """Exactly enough budget including the separator."""
    hits = [{"title": "A", "content": "x"}]
    # [A]\nx = 5 chars
    result = guide_context(hits, 5)
    assert result == "[A]\nx"


def test_one_char_short() -> None:
    """One character short of fitting a passage."""
    hits = [{"title": "A", "content": "x"}]
    # [A]\nx = 5 chars, budget 4 is too short
    result = guide_context(hits, 4)
    assert result == ""


def test_oversized_first() -> None:
    """First passage exceeds budget returns empty string."""
    hits = [{"title": "A", "content": "very long content"}]
    assert guide_context(hits, 5) == ""


def test_duplicates_preserve_first() -> None:
    """Duplicate title/content pairs are deduplicated, first preserved."""
    hits = [
        {"title": "A", "content": "hello"},
        {"title": "A", "content": "hello"},
        {"title": "B", "content": "world"},
    ]
    result = guide_context(hits, 1000)
    assert result == "[A]\nhello\n\n[B]\nworld"


def test_order_preserved() -> None:
    """Passages appear in the original order."""
    hits = [
        {"title": "First", "content": "one"},
        {"title": "Second", "content": "two"},
        {"title": "Third", "content": "three"},
    ]
    result = guide_context(hits, 1000)
    assert result == "[First]\none\n\n[Second]\ntwo\n\n[Third]\nthree"


def test_unicode() -> None:
    """Unicode characters are preserved exactly."""
    hits = [{"title": "héllo", "content": "wörld 🌍 café"}]
    result = guide_context(hits, 1000)
    assert result == "[héllo]\nwörld 🌍 café"


def test_negative_budget_raises() -> None:
    """Negative budget raises ValueError."""
    with pytest.raises(ValueError, match="budget must not be negative"):
        guide_context([], -1)


def test_path_sentinel_absent() -> None:
    """Output never includes a 'path' key or sentinel."""
    hits = [
        {"title": "A", "content": "x", "path": "/some/path"},
    ]
    result = guide_context(hits, 1000)
    assert "path" not in result
    assert "/some/path" not in result


def test_two_passages_exact_budget() -> None:
    """Two passages fit exactly with separator between them."""
    hits = [
        {"title": "A", "content": "x"},
        {"title": "B", "content": "y"},
    ]
    # [A]\nx\n\n[B]\ny = 5 + 2 + 5 = 12 chars
    result = guide_context(hits, 12)
    assert result == "[A]\nx\n\n[B]\ny"


def test_two_passages_one_short() -> None:
    """Two passages too short by one character fit only first."""
    hits = [
        {"title": "A", "content": "x"},
        {"title": "B", "content": "y"},
    ]
    # [A]\nx\n\n[B]\ny = 12 chars, budget 11 fits only first
    result = guide_context(hits, 11)
    assert result == "[A]\nx"


def test_dedup_across_duplicates() -> None:
    """Deduplication works across multiple identical entries."""
    hits = [
        {"title": "A", "content": "hello"},
        {"title": "A", "content": "hello"},
        {"title": "A", "content": "hello"},
        {"title": "B", "content": "world"},
    ]
    result = guide_context(hits, 1000)
    assert result.count("hello") == 1
    assert result == "[A]\nhello\n\n[B]\nworld"
