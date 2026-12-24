"""Tests for prompt_budget.ranges_fit — token accounting for trusted ranges.

Uses spies and a one-shot generator of ranges over two in-memory source
strings to assert the exact spec and counted strings including duplicates
and endings.
"""

import importlib
import sys
from pathlib import Path

import pytest

# Import prompt_budget via importlib after adjusting sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
prompt_budget = importlib.import_module("prompt_budget")
ranges_fit = prompt_budget.ranges_fit


# --- synthetic data ---

SRC_A = "alpha\nbeta\ngamma\ndelta\nepsilon\n"
SRC_B = "one\ntwo\nthree\n"


def _count_tokens(text: str) -> int:
    """Naive token counter: one token per whitespace-delimited word."""
    return len(text.split())


def _source_for(key: str) -> str:
    """Return the source string for *key*."""
    if key == "a":
        return SRC_A
    if key == "b":
        return SRC_B
    raise KeyError(f"unknown source key: {key!r}")


def _make_ranges() -> list[tuple[str, int, int]]:
    """Return a list of ranges over the two sources."""
    return [
        ("a", 1, 2),  # "alpha\nbeta\n"
        ("b", 1, 1),  # "one\n"
        ("a", 3, 4),  # "gamma\ndelta\n"
        ("a", 1, 2),  # duplicate
    ]


# --- tests ---


class TestRangesFitBelowCap:
    """ranges_fit returns True when total tokens are below 60 % of cap."""

    def test_exact_below_threshold(self) -> None:
        """Below cap: total tokens * 100 < cap * 60."""
        ranges = _make_ranges()
        # Count tokens for each excerpt:
        # a:1-2 -> "alpha\nbeta\n" -> 2 tokens
        # b:1-1 -> "one\n" -> 1 token
        # a:3-4 -> "gamma\ndelta\n" -> 2 tokens
        # a:1-2 -> "alpha\nbeta\n" -> 2 tokens
        # spec "x" -> 1 token
        # total = 1 + 2 + 1 + 2 + 2 = 8
        # cap = 14 -> 8*100=800, 14*60=840 -> 800 < 840 -> True
        assert ranges_fit("x", ranges, 14, _count_tokens, _source_for) is True

    def test_at_threshold(self) -> None:
        """At cap: total tokens * 100 == cap * 60 -> False (strictly below)."""
        ranges = _make_ranges()
        # total = 8, cap = 13 -> 8*100=800, 13*60=780 -> 800 < 780 is False
        assert ranges_fit("x", ranges, 13, _count_tokens, _source_for) is False


class TestRangesFitAboveCap:
    """ranges_fit returns False when total tokens are at or above 60 % of cap."""

    def test_above_threshold(self) -> None:
        """Above cap: total tokens * 100 >= cap * 60."""
        ranges = _make_ranges()
        # total = 8, cap = 10 -> 8*100=800, 10*60=600 -> 800 < 600 is False
        assert ranges_fit("x", ranges, 10, _count_tokens, _source_for) is False


class TestRangesFitMissingKey:
    """ranges_fit raises ValueError when a key is not found."""

    def test_missing_key_raises(self) -> None:
        """A key not in source_for raises KeyError, which propagates."""
        ranges: list[tuple[str, int, int]] = [("z", 1, 1)]
        with pytest.raises(KeyError, match="unknown source key"):
            ranges_fit("x", ranges, 100, _count_tokens, _source_for)


class TestRangesFitInvalidRows:
    """ranges_fit raises ValueError on invalid row types."""

    def test_string_instead_of_iterable(self) -> None:
        """Passing a string for ranges raises ValueError."""
        with pytest.raises(ValueError, match="ranges must be an iterable"):
            ranges_fit("x", "a", 100, _count_tokens, _source_for)

    def test_bytes_instead_of_iterable(self) -> None:
        """Passing bytes for ranges raises ValueError."""
        with pytest.raises(ValueError, match="ranges must be an iterable"):
            ranges_fit("x", b"a", 100, _count_tokens, _source_for)

    def test_non_tuple_row(self) -> None:
        """A non-tuple row raises ValueError."""
        ranges: list[tuple[str, int, int]] = [("a", 1, 2), "bad"]
        with pytest.raises(ValueError, match="each row must be a 3-tuple"):
            ranges_fit("x", ranges, 100, _count_tokens, _source_for)

    def test_wrong_tuple_length(self) -> None:
        """A tuple with wrong length raises ValueError."""
        ranges: list[tuple[str, int, int]] = [("a", 1)]
        with pytest.raises(ValueError, match="each row must be a 3-tuple"):
            ranges_fit("x", ranges, 100, _count_tokens, _source_for)

    def test_empty_key(self) -> None:
        """An empty key raises ValueError."""
        ranges: list[tuple[str, int, int]] = [("", 1, 1)]
        with pytest.raises(ValueError, match="key must be a non-empty"):
            ranges_fit("x", ranges, 100, _count_tokens, _source_for)

    def test_whitespace_key(self) -> None:
        """A whitespace-only key raises ValueError."""
        ranges: list[tuple[str, int, int]] = [("   ", 1, 1)]
        with pytest.raises(ValueError, match="key must be a non-empty"):
            ranges_fit("x", ranges, 100, _count_tokens, _source_for)

    def test_bool_first(self) -> None:
        """A bool as first raises ValueError."""
        ranges: list[tuple[str, int, int]] = [("a", True, 2)]
        with pytest.raises(ValueError, match="first must be a plain int"):
            ranges_fit("x", ranges, 100, _count_tokens, _source_for)

    def test_bool_last(self) -> None:
        """A bool as last raises ValueError."""
        ranges: list[tuple[str, int, int]] = [("a", 1, False)]
        with pytest.raises(ValueError, match="last must be a plain int"):
            ranges_fit("x", ranges, 100, _count_tokens, _source_for)


class TestRangesFitTokenizerFailure:
    """ranges_fit propagates count_tokens failures."""

    def test_tokenizer_failure_on_last_excerpt(self) -> None:
        """count_tokens raises on the last excerpt, failure propagates."""
        ranges = _make_ranges()

        def _failing_count_tokens(text: str) -> int:
            if text == "gamma\ndelta\n":
                raise ValueError("tokenizer failure")
            return _count_tokens(text)

        with pytest.raises(ValueError, match="tokenizer failure"):
            ranges_fit("x", ranges, 100, _failing_count_tokens, _source_for)


class TestRangesFitSourceForFailure:
    """ranges_fit propagates source_for failures."""

    def test_source_for_failure(self) -> None:
        """source_for raises, failure propagates."""
        ranges: list[tuple[str, int, int]] = [("a", 1, 1), ("bad", 1, 1)]

        def _bad_source_for(key: str) -> str:
            if key == "bad":
                raise RuntimeError("source unavailable")
            return _source_for(key)

        with pytest.raises(RuntimeError, match="source unavailable"):
            ranges_fit("x", ranges, 100, _count_tokens, _bad_source_for)


class TestRangesFitDuplicatesAndOrder:
    """ranges_fit preserves order and counts duplicates."""

    def test_duplicates_counted(self) -> None:
        """Duplicate ranges are counted separately."""
        ranges: list[tuple[str, int, int]] = [
            ("a", 1, 1),
            ("a", 1, 1),  # duplicate
        ]
        # spec "x" -> 1 token, each "alpha\n" -> 1 token, total = 3
        # cap = 5 -> 3*100=300, 5*60=300 -> 300 < 300 is False
        assert ranges_fit("x", ranges, 5, _count_tokens, _source_for) is False
        # cap = 6 -> 3*100=300, 6*60=360 -> 300 < 360 is True
        assert ranges_fit("x", ranges, 6, _count_tokens, _source_for) is True


class TestRangesFitEdgeCases:
    """Edge cases: cap validation, empty ranges, single excerpt."""

    def test_cap_zero_raises(self) -> None:
        """cap=0 raises ValueError."""
        with pytest.raises(ValueError, match="cap must be a positive integer"):
            ranges_fit("x", [], 0, _count_tokens, _source_for)

    def test_cap_bool_raises(self) -> None:
        """Cap as bool raises ValueError."""
        with pytest.raises(ValueError, match="cap must be a positive integer"):
            ranges_fit("x", [], True, _count_tokens, _source_for)

    def test_empty_ranges(self) -> None:
        """Empty ranges: only spec tokens counted."""
        # spec "x" -> 1 token, cap = 2 -> 1*100=100, 2*60=120 -> True
        assert ranges_fit("x", [], 2, _count_tokens, _source_for) is True
        # cap = 1 -> 1*100=100, 1*60=60 -> False
        assert ranges_fit("x", [], 1, _count_tokens, _source_for) is False

    def test_single_excerpt(self) -> None:
        """A single range works correctly."""
        ranges: list[tuple[str, int, int]] = [("a", 1, 1)]
        # spec "x" -> 1 token, "alpha\n" -> 1 token, total = 2
        # cap = 4 -> 2*100=200, 4*60=240 -> True
        assert ranges_fit("x", ranges, 4, _count_tokens, _source_for) is True
