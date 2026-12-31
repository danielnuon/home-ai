"""Tests for trial_evidence.candidates: distinct low-risk trial receipts."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
trial_evidence = importlib.import_module("trial_evidence")

_OK = {
    "sha": "a" * 40,
    "item": "trial-01",
    "risk": "R0",
    "owner_tapped": False,
    "reverted": False,
    "escape": False,
}


def _row(**kw: object) -> dict[str, object]:
    """A merge row with defaults, overridden by *kw*."""
    return {**_OK, **kw}


class TestBasic:
    """Empty, one and many: every list-shaped input."""

    def test_empty_merges(self) -> None:
        """No merges returns an empty tuple."""
        assert trial_evidence.candidates([], {}) == ()

    def test_one_eligible(self) -> None:
        """One eligible row returns a single candidate."""
        merges = [_row()]
        prs = {"trial-01": 1}
        assert trial_evidence.candidates(merges, prs) == (("trial-01", "trial-01", "a" * 40, 1),)

    def test_many_eligible(self) -> None:
        """Many eligible rows return all candidates in order."""
        merges = [
            _row(item="trial-01", sha="a" * 40),
            _row(item="trial-02", sha="b" * 40),
            _row(item="trial-03", sha="c" * 40),
        ]
        prs = {"trial-01": 1, "trial-02": 2, "trial-03": 3}
        result = trial_evidence.candidates(merges, prs)
        assert len(result) == 3
        assert result[0] == ("trial-01", "trial-01", "a" * 40, 1)
        assert result[1] == ("trial-02", "trial-02", "b" * 40, 2)
        assert result[2] == ("trial-03", "trial-03", "c" * 40, 3)


class TestRiskFiltering:
    """Wrong risk excluded."""

    def test_r1_excluded(self) -> None:
        """R1 risk rows are not eligible."""
        merges = [_row(risk="R1")]
        assert trial_evidence.candidates(merges, {"trial-01": 1}) == ()

    def test_r2_excluded(self) -> None:
        """R2 risk rows are not eligible."""
        merges = [_row(risk="R2")]
        assert trial_evidence.candidates(merges, {"trial-01": 1}) == ()


class TestFlags:
    """True/false flags vs 0, owner approval and revert excluded."""

    def test_owner_tapped_true_excluded(self) -> None:
        """owner_tapped True excludes the row."""
        merges = [_row(owner_tapped=True)]
        assert trial_evidence.candidates(merges, {"trial-01": 1}) == ()

    def test_reverted_true_excluded(self) -> None:
        """reverted True excludes the row."""
        merges = [_row(reverted=True)]
        assert trial_evidence.candidates(merges, {"trial-01": 1}) == ()

    def test_escape_true_excluded(self) -> None:
        """escape True excludes the row."""
        merges = [_row(escape=True)]
        assert trial_evidence.candidates(merges, {"trial-01": 1}) == ()

    def test_all_false_ok(self) -> None:
        """All flags False makes the row eligible."""
        merges = [_row(owner_tapped=False, reverted=False, escape=False)]
        prs = {"trial-01": 1}
        assert trial_evidence.candidates(merges, prs) == (("trial-01", "trial-01", "a" * 40, 1),)


class TestTaskIds:
    """Trial final task ids with suffixes, lookalikes excluded."""

    def test_note_suffix_accepted(self) -> None:
        """-note suffix is accepted."""
        merges = [_row(item="trial-01-note")]
        prs = {"trial-01-note": 1}
        assert trial_evidence.candidates(merges, prs) == (
            ("trial-01", "trial-01-note", "a" * 40, 1),
        )

    def test_fix1_suffix_accepted(self) -> None:
        """-fix1 suffix is accepted."""
        merges = [_row(item="trial-01-fix1")]
        prs = {"trial-01-fix1": 1}
        assert trial_evidence.candidates(merges, prs) == (
            ("trial-01", "trial-01-fix1", "a" * 40, 1),
        )

    def test_fix2_suffix_accepted(self) -> None:
        """-fix2 suffix is accepted."""
        merges = [_row(item="trial-01-fix2")]
        prs = {"trial-01-fix2": 1}
        assert trial_evidence.candidates(merges, prs) == (
            ("trial-01", "trial-01-fix2", "a" * 40, 1),
        )

    def test_drill_excluded(self) -> None:
        """Drill task ids are excluded."""
        merges = [_row(item="drill-01")]
        assert trial_evidence.candidates(merges, {"drill-01": 1}) == ()

    def test_intermediate_excluded(self) -> None:
        """Intermediate tasks are excluded."""
        merges = [_row(item="trial-01-branch")]
        assert trial_evidence.candidates(merges, {"trial-01-branch": 1}) == ()

    def test_no_suffix_accepted(self) -> None:
        """Plain trial-01 without suffix is accepted."""
        merges = [_row(item="trial-01")]
        prs = {"trial-01": 1}
        assert trial_evidence.candidates(merges, prs) == (("trial-01", "trial-01", "a" * 40, 1),)

    def test_trial_12_accepted(self) -> None:
        """trial-12 is accepted."""
        merges = [_row(item="trial-12")]
        prs = {"trial-12": 1}
        assert trial_evidence.candidates(merges, prs) == (("trial-12", "trial-12", "a" * 40, 1),)

    def test_trial_13_excluded(self) -> None:
        """trial-13 is excluded (only 1-12 allowed)."""
        merges = [_row(item="trial-13")]
        assert trial_evidence.candidates(merges, {"trial-13": 1}) == ()


class TestSha:
    """Bad SHA including trailing newline."""

    def test_uppercase_sha_rejected(self) -> None:
        """Uppercase hex SHA is rejected."""
        merges = [_row(sha="A" * 40)]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {"trial-01": 1})

    def test_short_sha_rejected(self) -> None:
        """Short SHA is rejected."""
        merges = [_row(sha="a" * 39)]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {"trial-01": 1})

    def test_long_sha_rejected(self) -> None:
        """Long SHA is rejected."""
        merges = [_row(sha="a" * 41)]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {"trial-01": 1})

    def test_sha_with_trailing_newline_rejected(self) -> None:
        """SHA with trailing newline is rejected."""
        merges = [_row(sha="a" * 40 + "\n")]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {"trial-01": 1})

    def test_non_string_sha_rejected(self) -> None:
        """Non-string SHA is rejected."""
        merges = [_row(sha=123)]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {"trial-01": 1})

    def test_missing_sha_rejected(self) -> None:
        """Missing SHA is rejected."""
        merges = [_row(sha=None)]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {"trial-01": 1})


class TestPrs:
    """Bool or missing PR."""

    def test_missing_pr_refused(self) -> None:
        """Missing PR is refused."""
        merges = [_row()]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {})

    def test_bool_pr_refused(self) -> None:
        """Bool PR value is refused."""
        merges = [_row()]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {"trial-01": True})

    def test_zero_pr_refused(self) -> None:
        """Zero PR is refused (must be positive)."""
        merges = [_row()]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {"trial-01": 0})

    def test_negative_pr_refused(self) -> None:
        """Negative PR is refused."""
        merges = [_row()]
        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
            trial_evidence.candidates(merges, {"trial-01": -1})

    def test_valid_pr_accepted(self) -> None:
        """Valid positive int PR is accepted."""
        merges = [_row()]
        assert trial_evidence.candidates(merges, {"trial-01": 42}) == (
            ("trial-01", "trial-01", "a" * 40, 42),
        )


class TestDuplicates:
    """Each duplicate identity."""

    def test_duplicate_trial_root_raises(self) -> None:
        """Duplicate trial root raises ValueError."""
        merges = [_row(item="trial-01"), _row(item="trial-01-note")]
        prs = {"trial-01": 1, "trial-01-note": 2}
        with pytest.raises(ValueError, match="invalid trial receipts"):
            trial_evidence.candidates(merges, prs)

    def test_duplicate_pr_raises(self) -> None:
        """Duplicate PR number raises ValueError."""
        merges = [_row(item="trial-01", sha="a" * 40), _row(item="trial-02", sha="b" * 40)]
        prs = {"trial-01": 1, "trial-02": 1}
        with pytest.raises(ValueError, match="invalid trial receipts"):
            trial_evidence.candidates(merges, prs)

    def test_duplicate_sha_raises(self) -> None:
        """Duplicate SHA raises ValueError."""
        merges = [_row(item="trial-01", sha="a" * 40), _row(item="trial-02", sha="a" * 40)]
        prs = {"trial-01": 1, "trial-02": 2}
        with pytest.raises(ValueError, match="invalid trial receipts"):
            trial_evidence.candidates(merges, prs)


class TestNonMapping:
    """Malformed nonmapping row."""

    def test_string_row_raises(self) -> None:
        """A string row raises ValueError."""
        with pytest.raises(ValueError, match="invalid trial receipts"):
            trial_evidence.candidates(["not a mapping"], {})

    def test_int_row_raises(self) -> None:
        """An int row raises ValueError."""
        with pytest.raises(ValueError, match="invalid trial receipts"):
            trial_evidence.candidates([42], {})


class TestErrorMessages:
    """No input text in errors."""

    def test_error_has_no_input_text(self) -> None:
        """Error message is fixed, not dependent on input."""
        with pytest.raises(ValueError) as exc_info:
            trial_evidence.candidates([42], {})
        assert str(exc_info.value) == "invalid trial receipts"
