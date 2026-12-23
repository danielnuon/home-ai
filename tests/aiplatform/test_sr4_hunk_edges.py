"""Tests for sr4: file headers are never accepted as defect lines."""

import importlib
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
seed_replay = importlib.import_module("seed_replay")

PATCH = (
    "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n"
    "diff --git a/y b/y\n--- a/y\n+++ b/y\n@@ -1 +1 @@\n-one\n+two\n"
)


class TestValidTargets:
    """review_item accepts only actual changed lines (5, 6, 11, 12)."""

    @pytest.mark.parametrize("n", [5, 6, 11, 12])
    def test_accepted_targets(self, n: int) -> None:
        """Line n is a valid target when it is a changed line."""
        item = seed_replay.review_item(1, PATCH, frozenset({n}))
        assert item is not None

    @pytest.mark.parametrize("n", [0, 1, 2, 3, 4, 7, 8, 9, 10, 13])
    def test_rejected_targets(self, n: int) -> None:
        """Line n is rejected when it is not a changed line."""
        with pytest.raises(ValueError):
            seed_replay.review_item(1, PATCH, frozenset({n}))


class TestInvalidNumber:
    """review_item rejects non-positive-plain-int numbers."""

    @pytest.mark.parametrize("number", [0, -1])
    def test_rejects_non_positive_int(self, number: int) -> None:
        """Negative or zero numbers raise ValueError."""
        with pytest.raises(ValueError):
            seed_replay.review_item(number, PATCH, frozenset({5}))

    def test_rejects_bool(self) -> None:
        """Boolean values raise ValueError."""
        with pytest.raises(ValueError):
            seed_replay.review_item(True, PATCH, frozenset({5}))

    def test_rejects_string(self) -> None:
        """String numbers raise ValueError."""
        with pytest.raises(ValueError):
            seed_replay.review_item("1", PATCH, frozenset({5}))

    def test_number_1_gives_review_1(self) -> None:
        """Number 1 produces item id 'review-1'."""
        item = seed_replay.review_item(1, PATCH, frozenset({5}))
        assert item.id == "review-1"
