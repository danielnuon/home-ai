"""Tests for adr_numbering_problems."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development.docs_checks import adr_numbering_problems


class TestEmptyAndSimple:
    """Tests for empty and simple inputs."""

    def test_empty_list(self):
        """Empty list returns no problems."""
        assert adr_numbering_problems([]) == []

    def test_single_missing(self):
        """Single ADR-0002 reports missing ADR-0001."""
        assert adr_numbering_problems(["ADR-0002"]) == ["missing ADR-0001"]

    def test_duplicate(self):
        """Duplicate ADR-0001 is reported."""
        assert adr_numbering_problems(["ADR-0001", "ADR-0001"]) == ["duplicate ADR-0001"]

    def test_malformed_lowercase(self):
        """Lowercase adr-0001 is malformed and ignored for numbering."""
        result = adr_numbering_problems(["adr-0001"])
        assert result == ["malformed adr-0001"]

    def test_malformed_short_number(self):
        """ADR-1 with short number is malformed and ignored for numbering."""
        result = adr_numbering_problems(["ADR-1"])
        assert result == ["malformed ADR-1"]


class TestHypothesis:
    """Hypothesis-based tests for adr_numbering_problems."""

    @given(
        n=st.integers(min_value=1, max_value=30),
        nums=st.lists(
            st.integers(min_value=1, max_value=30),
            min_size=1,
            max_size=30,
            unique=True,
        ),
    )
    @settings(max_examples=100)
    def test_complete_sequence_no_problems(self, n, nums):
        """Any shuffle of ADR-0001..ADR-n produces no problems."""
        if set(nums) == set(range(1, n + 1)):
            adr_ids = [f"ADR-{i:04d}" for i in nums]
            assert adr_numbering_problems(adr_ids) == []

    @given(
        n=st.integers(min_value=2, max_value=30),
        k=st.integers(min_value=1, max_value=29),
        nums=st.lists(
            st.integers(min_value=1, max_value=30),
            min_size=1,
            max_size=30,
            unique=True,
        ),
    )
    @settings(max_examples=100)
    def test_remove_one_gives_missing(self, n, k, nums):
        """Removing ADR-000k from ADR-0001..ADR-n gives exactly one missing."""
        if k < n and set(nums) == set(range(1, n + 1)) - {k}:
            adr_ids = [f"ADR-{i:04d}" for i in nums]
            assert adr_numbering_problems(adr_ids) == [f"missing ADR-{k:04d}"]
