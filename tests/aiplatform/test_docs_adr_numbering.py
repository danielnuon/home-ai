"""Tests for adr_numbering_problems in docs_checks."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development.docs_checks import adr_numbering_problems


class TestBasicCases:
    """Basic edge cases for adr_numbering_problems."""

    def test_empty_list(self):
        """Empty list returns empty problems."""
        assert adr_numbering_problems([]) == []

    def test_single_missing(self):
        """Single ADR-0002 reports missing ADR-0001."""
        assert adr_numbering_problems(["ADR-0002"]) == ["missing ADR-0001"]

    def test_duplicate(self):
        """Duplicate ADR-0001 reports duplicate."""
        assert adr_numbering_problems(["ADR-0001", "ADR-0001"]) == ["duplicate ADR-0001"]

    def test_malformed_ignored(self):
        """Malformed ids are reported but not used for numbering."""
        result = adr_numbering_problems(["adr-0001", "ADR-1"])
        assert "malformed adr-0001" in result
        assert "malformed ADR-1" in result

    def test_sequential_no_problems(self):
        """Sequential ADR-0001..ADR-0003 has no problems."""
        assert adr_numbering_problems(["ADR-0001", "ADR-0002", "ADR-0003"]) == []


class TestMissingAndDuplicates:
    """Tests for missing numbers and duplicates together."""

    def test_missing_and_duplicate(self):
        """Missing ADR-0002 and duplicate ADR-0003 reported."""
        result = adr_numbering_problems(["ADR-0001", "ADR-0003", "ADR-0003"])
        assert result == ["duplicate ADR-0003", "missing ADR-0002"]

    def test_malformed_with_valid(self):
        """Malformed ids alongside valid ones."""
        result = adr_numbering_problems(["ADR-0001", "bad-id", "ADR-0002"])
        assert result == ["malformed bad-id"]


class TestHypothesis:
    """Hypothesis-based tests for adr_numbering_problems."""

    @given(
        n=st.integers(min_value=1, max_value=30),
        perm=st.lists(
            st.integers(min_value=1, max_value=30),
            min_size=1,
            max_size=30,
            unique=True,
        ),
    )
    @settings(max_examples=100)
    def test_shuffle_no_problems(self, n, perm):
        """Any shuffle of ADR-0001..ADR-n has no problems."""
        if set(perm) == set(range(1, n + 1)):
            ids = [f"ADR-{i:04d}" for i in perm]
            assert adr_numbering_problems(ids) == []

    @given(
        n=st.integers(min_value=2, max_value=30),
        k=st.integers(min_value=1, max_value=29),
    )
    @settings(max_examples=100)
    def test_remove_one_gives_missing(self, n, k):
        """Removing ADR-k from ADR-0001..ADR-n gives exactly one missing."""
        if k < n:
            ids = [f"ADR-{i:04d}" for i in range(1, n + 1)]
            ids.remove(f"ADR-{k:04d}")
            expected = [f"missing ADR-{k:04d}"]
            assert adr_numbering_problems(ids) == expected
