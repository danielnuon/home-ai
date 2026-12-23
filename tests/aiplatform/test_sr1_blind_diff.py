"""Offline tests for seed_replay.review_item (decision sr1-blind-diff).

Tests additions and removals, multiple valid locations, duplicate false
positives and penalty floor, no result, huge digits, invalid ranges,
headers or context, two opaque jobs and exact line numbering.
"""

import importlib
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
seed_replay = importlib.import_module("seed_replay")


def _simple_patch() -> str:
    """A minimal diff with one addition and one deletion."""
    return (
        "diff --git a/f.py b/f.py\n"
        "--- a/f.py\n"
        "+++ b/f.py\n"
        "@@ -1,3 +1,3 @@\n"
        " line1\n"
        "-old\n"
        "+new\n"
        " line3\n"
    )


def _multi_hunk_patch() -> str:
    """A diff with two hunks and multiple changed lines."""
    return (
        "diff --git a/f.py b/f.py\n"
        "--- a/f.py\n"
        "+++ b/f.py\n"
        "@@ -1,2 +1,3 @@\n"
        " line1\n"
        "-old1\n"
        "+new1\n"
        "+extra\n"
        "@@ -5,2 +6,2 @@\n"
        " line5\n"
        "-old2\n"
        "+new2\n"
    )


# --- validation errors ---------------------------------------------------


class TestValidationErrors:
    """Input validation raises ValueError for bad inputs."""

    def test_bool_number(self) -> None:
        """A bool number is rejected."""
        with pytest.raises(ValueError):
            seed_replay.review_item(True, _simple_patch(), frozenset([6]))

    def test_zero_number(self) -> None:
        """Zero is not a positive int."""
        with pytest.raises(ValueError):
            seed_replay.review_item(0, _simple_patch(), frozenset([6]))

    def test_negative_number(self) -> None:
        """Negative numbers are rejected."""
        with pytest.raises(ValueError):
            seed_replay.review_item(-1, _simple_patch(), frozenset([6]))

    def test_empty_patch(self) -> None:
        """An empty patch string is rejected."""
        with pytest.raises(ValueError):
            seed_replay.review_item(1, "", frozenset([1]))

    def test_empty_targets(self) -> None:
        """An empty targets set is rejected."""
        with pytest.raises(ValueError):
            seed_replay.review_item(1, _simple_patch(), frozenset())

    def test_target_out_of_range(self) -> None:
        """A target beyond the patch line count is rejected."""
        with pytest.raises(ValueError):
            seed_replay.review_item(1, _simple_patch(), frozenset([999]))

    def test_header_target(self) -> None:
        """A header line target is rejected."""
        with pytest.raises(ValueError):
            seed_replay.review_item(1, _simple_patch(), frozenset([1]))

    def test_context_target(self) -> None:
        """A context line target is rejected."""
        with pytest.raises(ValueError):
            seed_replay.review_item(1, _simple_patch(), frozenset([5]))

    def test_bool_target(self) -> None:
        """A bool target is rejected."""
        with pytest.raises(ValueError):
            seed_replay.review_item(1, _simple_patch(), frozenset([True]))


# --- basic item construction ---------------------------------------------


class TestBasicItem:
    """The returned Item has the correct id and prompt structure."""

    def test_item_id(self) -> None:
        """The item id is review-<number>."""
        item = seed_replay.review_item(42, _simple_patch(), frozenset([6]))
        assert item.id == "review-42"

    def test_prompt_contains_numbered_lines(self) -> None:
        """The prompt numbers every line starting at 1."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        lines = item.prompt.split("\n\n", 1)[1].splitlines()
        assert lines[0] == "1: diff --git a/f.py b/f.py"
        assert lines[1] == "2: --- a/f.py"
        assert lines[2] == "3: +++ b/f.py"
        assert lines[3] == "4: @@ -1,3 +1,3 @@"

    def test_no_fixture_metadata_in_prompt(self) -> None:
        """The prompt does not include fixture metadata or verdicts."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        assert "metadata" not in item.prompt.lower()
        assert "verdict" not in item.prompt.lower()
        assert "bug" not in item.prompt.lower()


# --- scorer tests --------------------------------------------------------


class TestScorer:
    """The scorer returns correct scores for various outputs."""

    def test_single_target_hit(self) -> None:
        """Hitting one target gives 1.0."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        assert item.score("line 6") == 1.0

    def test_multiple_targets_all_hit(self) -> None:
        """Hitting all targets gives 1.0."""
        item = seed_replay.review_item(1, _multi_hunk_patch(), frozenset([6, 7, 12]))
        assert item.score("line 6 line 7 line 12") == 1.0

    def test_no_result(self) -> None:
        """No matching lines gives 0.0."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        assert item.score("no match") == 0.0

    def test_false_positive_penalty(self) -> None:
        """Each distinct false positive deducts 0.25."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        assert item.score("line 6 line 5") == 0.75

    def test_duplicate_false_positive(self) -> None:
        """Duplicate false positives count only once."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        assert item.score("line 6 line 5 line 5") == 0.75

    def test_penalty_floor(self) -> None:
        """Score floors at zero."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        assert item.score("line 5 line 7 line 8 line 9") == 0.0

    def test_huge_digits(self) -> None:
        """Huge digit strings do not raise."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        huge = "line " + "9" * 10000
        assert item.score(huge) == 0.0

    def test_addition_line_target(self) -> None:
        """A + line target is valid."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([7]))
        assert item.score("line 7") == 1.0

    def test_deletion_line_target(self) -> None:
        """A - line target is valid."""
        item = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        assert item.score("line 6") == 1.0

    def test_two_opaque_jobs(self) -> None:
        """Two separate calls produce independent items."""
        item_a = seed_replay.review_item(1, _simple_patch(), frozenset([6]))
        item_b = seed_replay.review_item(2, _simple_patch(), frozenset([7]))
        assert item_a.id == "review-1"
        assert item_b.id == "review-2"
        assert item_a.score("line 6") == 1.0
        assert item_b.score("line 6") == 0.0
        assert item_a.score("line 7") == 0.0
        assert item_b.score("line 7") == 1.0
