"""Tests for the search function in wayfinder."""

from aiplatform.wayfinder import search


def test_single_entry_match():
    """Index with one entry, query "hello", k=1 returns that entry."""
    index = [{"content": "hello world"}]
    result = search(index, "hello", k=1)
    assert result == [{"content": "hello world"}]


def test_two_entries_equal_score():
    """Two entries with equal score returned in index order."""
    index = [{"content": "hello world"}, {"content": "hello"}]
    result = search(index, "hello", k=2)
    assert result == [{"content": "hello world"}, {"content": "hello"}]


def test_no_matches():
    """Query "xyz" with no matches returns []."""
    index = [{"content": "hello world"}]
    result = search(index, "xyz", k=1)
    assert result == []


def test_k_zero():
    """k=0 returns []."""
    index = [{"content": "hello world"}]
    result = search(index, "hello", k=0)
    assert result == []


def test_k_larger_than_index():
    """K larger than index size returns all entries."""
    index = [{"content": "hello world"}, {"content": "foo bar"}]
    result = search(index, "hello", k=10)
    assert result == [{"content": "hello world"}]


def test_tie_breaking():
    """Two entries with equal score returned in original index order."""
    index = [
        {"content": "apple banana"},
        {"content": "cherry date"},
        {"content": "fig grape"},
    ]
    result = search(index, "apple cherry fig", k=3)
    assert result == [
        {"content": "apple banana"},
        {"content": "cherry date"},
        {"content": "fig grape"},
    ]


def test_negative_k_with_three_matches():
    """Negative k returns [] even when there are three matches."""
    index = [
        {"content": "alpha beta gamma"},
        {"content": "delta epsilon zeta"},
        {"content": "eta theta iota"},
    ]
    result = search(index, "alpha delta eta", k=-1)
    assert result == []


def test_blank_query():
    """Blank query returns []."""
    index = [{"content": "hello world"}]
    result = search(index, "", k=1)
    assert result == []


def test_mixed_case_multi_token_higher_score_later():
    """Mixed-case multi-token query where highest-scoring match is later in list."""
    index = [
        {"content": "hello"},
        {"content": "Hello World Foo Bar"},
        {"content": "world"},
    ]
    result = search(index, "Hello World", k=3)
    assert result == [
        {"content": "Hello World Foo Bar"},
        {"content": "hello"},
        {"content": "world"},
    ]


def test_two_tied_scores_after_higher():
    """Two tied scores follow the highest-scoring match in original order."""
    index = [
        {"content": "alpha beta gamma delta"},
        {"content": "alpha beta"},
        {"content": "alpha gamma"},
    ]
    result = search(index, "alpha beta gamma", k=3)
    assert result == [
        {"content": "alpha beta gamma delta"},
        {"content": "alpha beta"},
        {"content": "alpha gamma"},
    ]
