"""Tests for canary_score: five synthetic public replay scores."""

import pytest

from aiplatform.inference.canary import canary_score

EXPECTED = ["task-a", "task-b", "task-c", "task-d", "task-e"]


# --- happy paths ----------------------------------------------------------


class TestHappyPath:
    """Normal operation with valid inputs."""

    def test_perfect_scores(self):
        """All scores are 100."""
        results = [(tid, 100) for tid in EXPECTED]
        mean, dropped = canary_score(EXPECTED, results, baseline=100)
        assert mean == 100.0
        assert dropped is False

    def test_all_zero_scores(self):
        """All scores are 0."""
        results = [(tid, 0) for tid in EXPECTED]
        mean, dropped = canary_score(EXPECTED, results, baseline=0)
        assert mean == 0.0
        assert dropped is False

    def test_exactly_at_threshold(self):
        """Sum == 5 * (baseline - 10) → not dropped."""
        baseline = 50
        results = [(tid, 40) for tid in EXPECTED]
        mean, dropped = canary_score(EXPECTED, results, baseline)
        assert mean == 40.0
        assert dropped is False

    def test_fractionally_over_threshold(self):
        """Sum > 5 * (baseline - 10) → not dropped."""
        baseline = 50
        results = [("task-a", 41), ("task-b", 40), ("task-c", 40), ("task-d", 40), ("task-e", 40)]
        mean, dropped = canary_score(EXPECTED, results, baseline)
        assert mean == 40.2
        assert dropped is False

    def test_fractionally_under_threshold(self):
        """Sum < 5 * (baseline - 10) → dropped."""
        baseline = 50
        results = [("task-a", 39), ("task-b", 40), ("task-c", 40), ("task-d", 40), ("task-e", 40)]
        mean, dropped = canary_score(EXPECTED, results, baseline)
        assert mean == 39.8
        assert dropped is True

    def test_results_in_any_order(self):
        """Results can be in any order."""
        shuffled = list(reversed(EXPECTED))
        results = [(tid, 50) for tid in shuffled]
        mean, dropped = canary_score(EXPECTED, results, baseline=50)
        assert mean == 50.0
        assert dropped is False


# --- edge cases: malformed input ------------------------------------------


class TestMalformedInput:
    """ValueError for every kind of bad input."""

    def test_empty_sequence(self):
        """Empty expected sequence raises ValueError."""
        with pytest.raises(ValueError, match="empty"):
            canary_score([], [], baseline=50)

    def test_bare_string_instead_of_sequence(self):
        """A bare string instead of a sequence raises ValueError."""
        with pytest.raises(ValueError, match="sequence"):
            canary_score("task-a", [], baseline=50)

    def test_bool_in_expected(self):
        """Boolean in expected ids raises ValueError."""
        with pytest.raises(ValueError, match="bool"):
            canary_score([True, "task-b", "task-c", "task-d", "task-e"], [], baseline=50)

    def test_bool_in_results(self):
        """Boolean score in results raises ValueError."""
        results = [("task-a", True)]
        with pytest.raises(ValueError, match="bool"):
            canary_score(EXPECTED, results, baseline=50)

    def test_bool_baseline(self):
        """Boolean baseline raises ValueError."""
        with pytest.raises(ValueError, match="bool"):
            canary_score(EXPECTED, [], baseline=True)

    def test_out_of_range_baseline(self):
        """Baseline outside 0..100 raises ValueError."""
        with pytest.raises(ValueError, match=r"0\.\.100"):
            canary_score(EXPECTED, [], baseline=101)

    def test_out_of_range_score(self):
        """Score outside 0..100 raises ValueError."""
        results = [("task-a", 101)]
        with pytest.raises(ValueError, match=r"0\.\.100"):
            canary_score(EXPECTED, results, baseline=50)

    def test_duplicate_expected_ids(self):
        """Duplicate ids in expected raises ValueError."""
        dup = ["task-a", "task-a", "task-c", "task-d", "task-e"]
        with pytest.raises(ValueError, match="duplicate"):
            canary_score(dup, [], baseline=50)

    def test_duplicate_result_ids(self):
        """Duplicate ids in results raises ValueError."""
        results = [("task-a", 50), ("task-a", 60), ("task-c", 50), ("task-d", 50), ("task-e", 50)]
        with pytest.raises(ValueError, match="duplicate"):
            canary_score(EXPECTED, results, baseline=50)

    def test_missing_result_id(self):
        """Missing result id raises ValueError."""
        results = [("task-a", 50), ("task-b", 50), ("task-c", 50), ("task-d", 50)]
        with pytest.raises(ValueError, match="missing"):
            canary_score(EXPECTED, results, baseline=50)

    def test_extra_result_id(self):
        """Extra result id raises ValueError."""
        results = [(tid, 50) for tid in EXPECTED]
        results.append(("task-f", 50))
        with pytest.raises(ValueError, match="extra"):
            canary_score(EXPECTED, results, baseline=50)

    def test_blank_id(self):
        """Blank expected id raises ValueError."""
        with pytest.raises(ValueError, match="blank"):
            canary_score(["", "task-b", "task-c", "task-d", "task-e"], [], baseline=50)

    def test_whitespace_padded_id(self):
        """Whitespace-padded ids are stripped and accepted."""
        padded = [" task-a ", "task-b", "task-c", "task-d", "task-e"]
        results = [("task-a", 50), ("task-b", 50), ("task-c", 50), ("task-d", 50), ("task-e", 50)]
        mean, _dropped = canary_score(padded, results, baseline=50)
        assert mean == 50.0

    def test_final_malformed_row(self):
        """Extra result row raises ValueError."""
        results = [
            ("task-a", 50),
            ("task-b", 50),
            ("task-c", 50),
            ("task-d", 50),
            ("task-e", 50),
            ("extra", 50),
        ]
        with pytest.raises(ValueError, match="extra"):
            canary_score(EXPECTED, results, baseline=50)

    @pytest.mark.parametrize("bad", [("a", 1, 2), ["a", 1], ("a",)])
    def test_result_that_is_no_pair(self, bad):
        """A result that isn't a tuple of two raises ValueError."""
        results = [*((tid, 50) for tid in EXPECTED[:4]), bad]
        with pytest.raises(ValueError, match="tuple"):
            canary_score(EXPECTED, results, baseline=50)


# --- one-shot generator ---------------------------------------------------


class TestGenerator:
    """Results can be a one-shot generator."""

    def test_generator_results(self):
        """Generator as results works correctly."""

        def gen():
            for tid in EXPECTED:
                yield (tid, 75)

        mean, dropped = canary_score(EXPECTED, gen(), baseline=50)
        assert mean == 75.0
        assert dropped is False
