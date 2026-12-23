"""Offline tests for seed_replay.review_suite (decision sr2-blind-suite).

Tests empty suite, duplicate ids, duplicate patches, mapping, isolation,
and exact scores via run_suite with a deterministic fake solver.
"""

import importlib
import sys
from pathlib import Path

import pytest

from aiplatform.inference.selector.suites import Item, run_suite

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
seed_replay = importlib.import_module("seed_replay")


_PATCH_A = (
    "diff --git a/f.py b/f.py\n"
    "--- a/f.py\n"
    "+++ b/f.py\n"
    "@@ -1,3 +1,3 @@\n"
    " line1\n"
    "-old\n"
    "+new\n"
    " line3\n"
)

_PATCH_B = (
    "diff --git a/g.py b/g.py\n"
    "--- a/g.py\n"
    "+++ b/g.py\n"
    "@@ -1,2 +1,3 @@\n"
    " line1\n"
    "-old1\n"
    "+new1\n"
    "+extra\n"
)


def _fake_solver(item: Item, _attempt: int) -> str:
    """Return a deterministic answer that scores 1.0 for every item."""
    # Both patches have line 6 as a valid target (the -old line).
    return "line 6"


class TestReviewSuiteValidation:
    """Input validation raises ValueError for bad inputs."""

    def test_empty_suite(self) -> None:
        """An empty suite raises ValueError."""
        with pytest.raises(ValueError, match="suite must not be empty"):
            seed_replay.review_suite([])

    def test_empty_suite_generator(self) -> None:
        """An empty generator raises ValueError."""
        with pytest.raises(ValueError, match="suite must not be empty"):
            seed_replay.review_suite(iter([]))

    def test_blank_fixture_id(self) -> None:
        """A blank fixture_id raises ValueError."""
        with pytest.raises(ValueError, match="fixture_id must not be blank"):
            seed_replay.review_suite([("", _PATCH_A, frozenset([6]))])

    def test_repeated_fixture_id(self) -> None:
        """Repeated fixture_id raises ValueError."""
        with pytest.raises(ValueError, match="duplicate fixture_id"):
            seed_replay.review_suite(
                [
                    ("a", _PATCH_A, frozenset([6])),
                    ("a", _PATCH_B, frozenset([7])),
                ]
            )

    def test_duplicate_patch_text(self) -> None:
        """Duplicate exact patch text raises ValueError."""
        with pytest.raises(ValueError, match="duplicate patch text"):
            seed_replay.review_suite(
                [
                    ("a", _PATCH_A, frozenset([6])),
                    ("b", _PATCH_A, frozenset([7])),
                ]
            )


class TestReviewSuiteMapping:
    """Mapping from opaque Item id to fixture id is correct."""

    def test_mapping_matches_fixture_ids(self) -> None:
        """Mapping maps each Item id to its fixture_id."""
        cases = [
            ("fixture-x", _PATCH_A, frozenset([6])),
            ("fixture-y", _PATCH_B, frozenset([7])),
        ]
        items, mapping = seed_replay.review_suite(cases)
        assert len(items) == 2
        assert len(mapping) == 2
        assert mapping[items[0].id] == "fixture-x"
        assert mapping[items[1].id] == "fixture-y"

    def test_mapping_keys_are_item_ids(self) -> None:
        """Mapping keys are the Item ids."""
        cases = [("f1", _PATCH_A, frozenset([6]))]
        items, mapping = seed_replay.review_suite(cases)
        assert set(mapping.keys()) == {items[0].id}

    def test_mapping_values_are_fixture_ids(self) -> None:
        """Mapping values are the fixture ids."""
        cases = [("f1", _PATCH_A, frozenset([6]))]
        _items, mapping = seed_replay.review_suite(cases)
        assert set(mapping.values()) == {"f1"}


class TestReviewSuiteOrdering:
    """Items are in the supplied order with sequential numbering."""

    def test_items_in_supplied_order(self) -> None:
        """Items appear in the order of the input cases."""
        cases = [
            ("first", _PATCH_A, frozenset([6])),
            ("second", _PATCH_B, frozenset([7])),
        ]
        items, _ = seed_replay.review_suite(cases)
        assert items[0].id == "review-1"
        assert items[1].id == "review-2"

    def test_one_shot_input(self) -> None:
        """A one-shot iterable (list) works correctly."""
        cases = [
            ("a", _PATCH_A, frozenset([6])),
            ("b", _PATCH_B, frozenset([7])),
        ]
        items, mapping = seed_replay.review_suite(cases)
        assert len(items) == 2
        assert mapping[items[0].id] == "a"
        assert mapping[items[1].id] == "b"


class TestReviewSuiteIsolation:
    """Each item's scorer is independent."""

    def test_scorers_are_independent(self) -> None:
        """Scoring one item does not affect another."""
        cases = [
            ("a", _PATCH_A, frozenset([6])),
            ("b", _PATCH_B, frozenset([7])),
        ]
        items, _ = seed_replay.review_suite(cases)
        # Item 1 targets line 6, item 2 targets line 7.
        assert items[0].score("line 6") == 1.0
        assert items[0].score("line 7") == 0.0
        assert items[1].score("line 7") == 1.0
        assert items[1].score("line 6") == 0.0


class TestReviewSuiteRunSuite:
    """Integration with run_suite and exact scores."""

    def test_run_suite_exact_scores(self) -> None:
        """run_suite returns exact scores for a deterministic solver."""
        cases = [
            ("f1", _PATCH_A, frozenset([6])),
            ("f2", _PATCH_B, frozenset([6])),
        ]
        items, _ = seed_replay.review_suite(cases)
        result = run_suite(items, _fake_solver)
        # Both items score 1.0 with the fake solver.
        assert result.score == 1.0
        assert result.pass_at[1] == 1.0

    def test_run_suite_partial_score(self) -> None:
        """A solver that misses some targets gets partial scores."""

        def partial_solver(item: Item, _attempt: int) -> str:
            return "line 6"

        cases = [
            ("f1", _PATCH_A, frozenset([6])),
            ("f2", _PATCH_B, frozenset([7])),
        ]
        items, _ = seed_replay.review_suite(cases)
        result = run_suite(items, partial_solver)
        # f1 scores 1.0 (line 6 is target), f2 scores 0.0 (line 6 not target).
        assert result.score == 0.5
        assert result.pass_at[1] == 0.5

    def test_run_suite_no_answers(self) -> None:
        """A solver that gives no answer scores 0.0."""

        def no_answer_solver(_item: Item, _attempt: int) -> str:
            return "no match"

        cases = [("f1", _PATCH_A, frozenset([6]))]
        items, _ = seed_replay.review_suite(cases)
        result = run_suite(items, no_answer_solver)
        assert result.score == 0.0
        assert result.pass_at[1] == 0.0
