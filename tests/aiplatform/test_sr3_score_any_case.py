"""Tests for sr3: score a reviewer's answer however it capitalizes 'line'."""

import importlib
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
seed_replay = importlib.import_module("seed_replay")

_PATCH = (
    "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n\\ No newline at end of file\n+new\n"
)


class TestValidSourceLines:
    """_valid_source_lines should skip backslash lines inside hunks."""

    def test_target_7_accepted(self) -> None:
        """Line 7 (the +new line) is a valid target."""
        item = seed_replay.review_item(1, _PATCH, frozenset([7]))
        assert item.id == "review-1"

    def test_target_6_raises(self) -> None:
        """Line 6 (the backslash marker) is not a valid target."""
        with pytest.raises(ValueError):
            seed_replay.review_item(1, _PATCH, frozenset([6]))


class TestScorerCaseInsensitive:
    """The scorer should match 'line' regardless of case."""

    def _make_item(self) -> seed_replay.Item:
        return seed_replay.review_item(1, _PATCH, frozenset([5]))

    def test_lowercase_line_5(self) -> None:
        """Lowercase 'line 5' scores 1.0."""
        assert self._make_item().score("line 5") == 1.0

    def test_capitalized_Line_5(self) -> None:
        """Capitalized 'Line 5' scores 1.0."""
        assert self._make_item().score("Line 5") == 1.0

    def test_bold_Line_5(self) -> None:
        """Bold '**Line 5**' scores 1.0."""
        assert self._make_item().score("**Line 5**") == 1.0

    def test_uppercase_LINE_5(self) -> None:
        """Uppercase 'LINE 5' scores 1.0."""
        assert self._make_item().score("LINE 5") == 1.0


class TestScorerBaseline:
    """'baseline N' should not count as naming line N."""

    def test_baseline_5_scores_zero(self) -> None:
        """'baseline 5' alone scores 0.0."""
        item = seed_replay.review_item(1, _PATCH, frozenset([5]))
        assert item.score("baseline 5") == 0.0

    def test_line_5_not_baseline_9(self) -> None:
        """'Line 5, not the baseline 9' scores 1.0."""
        item = seed_replay.review_item(1, _PATCH, frozenset([5]))
        assert item.score("Line 5, not the baseline 9") == 1.0


class TestScorerMultipleTargets:
    """Scoring with multiple targets."""

    def test_line_5_and_line_7(self) -> None:
        """Two targets found, one correct: score is 0.75."""
        item = seed_replay.review_item(1, _PATCH, frozenset([5]))
        assert item.score("Line 5 and line 7") == 0.75


class TestReviewSuiteFixtureId:
    """review_suite should reject fixture_id that is blank after strip()."""

    def test_spaces_fixture_id_raises(self) -> None:
        """A fixture_id of only spaces raises ValueError."""
        with pytest.raises(ValueError):
            seed_replay.review_suite([("  ", _PATCH, frozenset([5]))])
