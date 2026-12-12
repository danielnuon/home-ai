"""Tests for adr_numbering_problems in src/aiplatform/development/docs_checks.py."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development.docs_checks import adr_numbering_problems

# ---------------------------------------------------------------------------
# Part 1: basic / property tests
# ---------------------------------------------------------------------------


@given(ids=st.lists(st.text(min_size=1), max_size=50))
@settings(max_examples=200, deadline=None)
def test_any_list_of_text_ids_never_raises_and_returns_strings(ids):
    """Any list of text ids never raises and every returned item is a string."""
    result = adr_numbering_problems(ids)
    assert isinstance(result, list)
    for item in result:
        assert isinstance(item, str)


@given(n=st.integers(min_value=1, max_value=50))
@settings(max_examples=200, deadline=None)
def test_gap_free_sequence_returns_empty_list(n):
    """A gap-free sequence ADR-1..ADR-n gives an empty list."""
    ids = [f"ADR-{i:04d}" for i in range(1, n + 1)]
    assert adr_numbering_problems(ids) == []


@given(n=st.integers(min_value=2, max_value=50))
@settings(max_examples=200, deadline=None)
def test_duplicate_id_is_reported(n):
    """A duplicate id is reported in the result."""
    ids = [f"ADR-{i:04d}" for i in range(1, n + 1)]
    ids.append(f"ADR-{n:04d}")
    result = adr_numbering_problems(ids)
    assert any("duplicate" in item for item in result)


@given(n=st.integers(min_value=3, max_value=50))
@settings(max_examples=200, deadline=None)
def test_gap_is_reported(n):
    """A gap in the sequence is reported as a missing id."""
    ids = [f"ADR-{i:04d}" for i in range(1, n + 1)]
    ids.remove(f"ADR-{n // 2:04d}")
    result = adr_numbering_problems(ids)
    assert any("missing" in item for item in result)


@given(text=st.text(min_size=1, alphabet="abcdefghijklmnopqrstuvwxyz0123456789-"))
@settings(max_examples=200, deadline=None)
def test_malformed_id_is_reported(text):
    """A malformed id (not matching ADR-NNNN) is reported."""
    ids = ["ADR-0001", "ADR-0002", text]
    result = adr_numbering_problems(ids)
    assert any("malformed" in item for item in result)


# ---------------------------------------------------------------------------
# Part 2: order-independence and determinism
# ---------------------------------------------------------------------------


@given(ids=st.lists(st.text(min_size=1, max_size=10), min_size=1, max_size=20))
@settings(max_examples=200, deadline=None)
def test_order_does_not_change_problems_reported(ids):
    """Shuffling input does not change which problems are reported."""
    result1 = adr_numbering_problems(ids)
    import random

    rng = random.Random(42)
    shuffled = list(ids)
    rng.shuffle(shuffled)
    result2 = adr_numbering_problems(shuffled)
    assert set(result1) == set(result2)


@given(ids=st.lists(st.text(min_size=1, max_size=10), min_size=1, max_size=20))
@settings(max_examples=200, deadline=None)
def test_result_is_deterministic(ids):
    """Calling the function twice with the same input yields identical results."""
    result1 = adr_numbering_problems(ids)
    result2 = adr_numbering_problems(ids)
    assert result1 == result2


@given(n=st.integers(min_value=1, max_value=50))
@settings(max_examples=200, deadline=None)
def test_empty_list_returns_empty_list(n):
    """An empty list of ids returns an empty list of problems."""
    assert adr_numbering_problems([]) == []
