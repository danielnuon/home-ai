"""Offline tests for progress verification of trial evidence."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
trial_evidence = __import__("trial_evidence")

GOOD_SHA = "a" * 40
GOOD_SHA2 = "b" * 40


def _sha_for(i: int) -> str:
    """Return a unique 40-char lowercase hex SHA for index i."""
    return hex(i)[2:].zfill(40)


def _make_row(trial_num: int, sha: str, risk: str = "R0") -> dict[str, object]:
    """Build a merge row for a trial item."""
    item = f"trial-{trial_num:02d}"
    return {
        "item": item,
        "sha": sha,
        "risk": risk,
        "owner_tapped": False,
        "reverted": False,
        "escape": False,
    }


def _make_conf(
    pr_num: int, sha: str, ci: bool = True, no_int: bool = True
) -> tuple[str, bool, bool]:
    """Build a confirmation entry."""
    return (sha, ci, no_int)


class TestProgressBasic:
    """Basic progress counting with matching confirmations."""

    def test_no_candidates_no_confirmations(self) -> None:
        """No merges and no confirmations yields zero everything."""
        result = trial_evidence.progress([], {}, {})
        assert result == {"candidates": 0, "confirmed": 0, "remaining": 10}

    def test_candidates_no_confirmations(self) -> None:
        """Merges without confirmations yields candidates but zero confirmed."""
        merges = [_make_row(i, _sha_for(i)) for i in range(1, 4)]
        prs = {f"trial-{i:02d}": i for i in range(1, 4)}
        result = trial_evidence.progress(merges, prs, {})
        assert result == {"candidates": 3, "confirmed": 0, "remaining": 10}

    def test_one_confirmed(self) -> None:
        """One merge with matching confirmation yields one confirmed."""
        merges = [_make_row(1, GOOD_SHA)]
        prs = {"trial-01": 1}
        confs = {1: (GOOD_SHA, True, True)}
        result = trial_evidence.progress(merges, prs, confs)
        assert result == {"candidates": 1, "confirmed": 1, "remaining": 9}


class TestProgressEdgeCases:
    """Edge cases: SHA mismatch, failed CI, missing evidence."""

    def test_sha_mismatch(self) -> None:
        """Different SHA in confirmation does not count as confirmed."""
        merges = [_make_row(1, GOOD_SHA)]
        prs = {"trial-01": 1}
        confs = {1: (GOOD_SHA2, True, True)}
        result = trial_evidence.progress(merges, prs, confs)
        assert result["confirmed"] == 0

    def test_failed_ci(self) -> None:
        """Failed CI flag prevents confirmation."""
        merges = [_make_row(1, GOOD_SHA)]
        prs = {"trial-01": 1}
        confs = {1: (GOOD_SHA, False, True)}
        result = trial_evidence.progress(merges, prs, confs)
        assert result["confirmed"] == 0

    def test_frontier_intervention(self) -> None:
        """Frontier intervention flag prevents confirmation."""
        merges = [_make_row(1, GOOD_SHA)]
        prs = {"trial-01": 1}
        confs = {1: (GOOD_SHA, True, False)}
        result = trial_evidence.progress(merges, prs, confs)
        assert result["confirmed"] == 0

    def test_missing_evidence_for_pr(self) -> None:
        """Confirmation for unknown PR does not count."""
        merges = [_make_row(1, GOOD_SHA)]
        prs = {"trial-01": 1}
        confs = {2: (GOOD_SHA, True, True)}
        result = trial_evidence.progress(merges, prs, confs)
        assert result["confirmed"] == 0


class TestProgressValidation:
    """Validation of confirmation input."""

    def test_bool_as_key_rejected(self) -> None:
        """Bool keys raise ValueError for confirmation."""
        merges: list = []
        prs: dict = {}
        confs: dict = {True: (GOOD_SHA, True, True)}
        with pytest.raises(ValueError, match="invalid trial confirmation"):
            trial_evidence.progress(merges, prs, confs)

    def test_nonpositive_key_rejected(self) -> None:
        """Zero key raises ValueError for confirmation."""
        merges: list = []
        prs: dict = {}
        confs = {0: (GOOD_SHA, True, True)}
        with pytest.raises(ValueError, match="invalid trial confirmation"):
            trial_evidence.progress(merges, prs, confs)

    def test_negative_key_rejected(self) -> None:
        """Negative key raises ValueError for confirmation."""
        merges: list = []
        prs: dict = {}
        confs = {-1: (GOOD_SHA, True, True)}
        with pytest.raises(ValueError, match="invalid trial confirmation"):
            trial_evidence.progress(merges, prs, confs)

    def test_bogus_tuple_shape(self) -> None:
        """Tuple with wrong length raises ValueError for confirmation."""
        merges: list = []
        prs: dict = {}
        confs = {1: (GOOD_SHA, True)}
        with pytest.raises(ValueError, match="invalid trial confirmation"):
            trial_evidence.progress(merges, prs, confs)

    def test_integer_as_bool_rejected(self) -> None:
        """Integer where bool expected raises ValueError for confirmation."""
        merges: list = []
        prs: dict = {}
        confs = {1: (GOOD_SHA, 1, True)}
        with pytest.raises(ValueError, match="invalid trial confirmation"):
            trial_evidence.progress(merges, prs, confs)

    def test_invalid_sha_rejected(self) -> None:
        """Short SHA raises ValueError for confirmation."""
        merges: list = []
        prs: dict = {}
        confs = {1: ("short", True, True)}
        with pytest.raises(ValueError, match="invalid trial confirmation"):
            trial_evidence.progress(merges, prs, confs)

    def test_uppercase_sha_rejected(self) -> None:
        """Uppercase SHA raises ValueError for confirmation."""
        merges: list = []
        prs: dict = {}
        confs = {1: ("A" * 40, True, True)}
        with pytest.raises(ValueError, match="invalid trial confirmation"):
            trial_evidence.progress(merges, prs, confs)

    def test_none_value_rejected(self) -> None:
        """None confirmation value raises ValueError."""
        merges: list = []
        prs: dict = {}
        confs = {1: None}
        with pytest.raises(ValueError, match="invalid trial confirmation"):
            trial_evidence.progress(merges, prs, confs)


class TestProgressCounts:
    """Independently verified counts for various confirmation scenarios."""

    def test_9_confirmed_out_of_12(self) -> None:
        """Nine exact matches yield nine confirmed and one remaining."""
        merges = [_make_row(i, _sha_for(i)) for i in range(1, 13)]
        prs = {f"trial-{i:02d}": i for i in range(1, 13)}
        confs: dict[int, tuple[str, bool, bool]] = {}
        for i in range(1, 13):
            sha = _sha_for(i)
            if i <= 9:
                confs[i] = (sha, True, True)
            else:
                confs[i] = (GOOD_SHA2, True, True)
        result = trial_evidence.progress(merges, prs, confs)
        assert result == {"candidates": 12, "confirmed": 9, "remaining": 1}

    def test_10_confirmed_out_of_12(self) -> None:
        """Ten exact matches yield ten confirmed and zero remaining."""
        merges = [_make_row(i, _sha_for(i)) for i in range(1, 13)]
        prs = {f"trial-{i:02d}": i for i in range(1, 13)}
        confs: dict[int, tuple[str, bool, bool]] = {}
        for i in range(1, 13):
            sha = _sha_for(i)
            if i <= 10:
                confs[i] = (sha, True, True)
            else:
                confs[i] = (GOOD_SHA2, True, True)
        result = trial_evidence.progress(merges, prs, confs)
        assert result == {"candidates": 12, "confirmed": 10, "remaining": 0}

    def test_12_confirmed_out_of_12(self) -> None:
        """All twelve exact matches yield twelve confirmed and zero remaining."""
        merges = [_make_row(i, _sha_for(i)) for i in range(1, 13)]
        prs = {f"trial-{i:02d}": i for i in range(1, 13)}
        confs: dict[int, tuple[str, bool, bool]] = {}
        for i in range(1, 13):
            sha = _sha_for(i)
            confs[i] = (sha, True, True)
        result = trial_evidence.progress(merges, prs, confs)
        assert result == {"candidates": 12, "confirmed": 12, "remaining": 0}

    def test_assisted_work_not_confirmed(self) -> None:
        """Frontier intervention prevents confirmation even with matching SHA."""
        merges = [_make_row(1, GOOD_SHA)]
        prs = {"trial-01": 1}
        confs = {1: (GOOD_SHA, True, False)}
        result = trial_evidence.progress(merges, prs, confs)
        assert result["confirmed"] == 0

    def test_unknown_pr_not_counted(self) -> None:
        """Confirmation for PR not in candidates does not count."""
        merges = [_make_row(1, GOOD_SHA)]
        prs = {"trial-01": 1}
        confs = {99: (GOOD_SHA, True, True)}
        result = trial_evidence.progress(merges, prs, confs)
        assert result["confirmed"] == 0
