"""Tests for scripts/local-coder/recovery_step.next_action.

Table-driven tests covering all valid pr_state and check combinations,
edge cases for tree mismatch, changed base during review, closed PR,
idempotent already-merged receipt, wrong flags, and malformed hashes.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
recovery_step = __import__("importlib").import_module("recovery_step")

VALID_SHA = "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"
NONZERO_SHA = "0000000000000000000000000000000000000001"
ZERO_SHA = "0000000000000000000000000000000000000000"
SHORT_SHA = "deadbeef"
UPPER_SHA = "DEADBEEFDEADBEEFDEADBEEFDEADBEEFDEADBEEF"


def _kw(**overrides: object) -> dict:
    """Merge defaults with overrides for a next_action call."""
    return {
        "head_matches": True,
        "tree_matches": True,
        "pr_state": "missing",
        "check": "pending",
        "merged_sha": None,
        **overrides,
    }


class TestTreeMismatch:
    """A tree mismatch always returns park, regardless of other state."""

    @pytest.mark.parametrize(
        "pr_state,check,sha",
        [
            ("missing", "pending", None),
            ("open", "success", None),
            ("open", "failure", None),
            ("closed", "pending", None),
            ("merged", "success", VALID_SHA),
        ],
    )
    def test_tree_mismatch_parks(self, pr_state: str, check: str, sha: str | None) -> None:
        """Tree mismatch always returns park."""
        result = recovery_step.next_action(
            head_matches=True,
            tree_matches=False,
            pr_state=pr_state,
            check=check,
            merged_sha=sha,
        )
        assert result == "park"


class TestMissingPR:
    """A missing PR returns propose."""

    def test_missing_pr_proposes(self) -> None:
        """Missing PR returns propose when head matches and tree matches."""
        result = recovery_step.next_action(**_kw(pr_state="missing"))
        assert result == "propose"


class TestOpenPR:
    """Open PR decisions depend on the CI check."""

    def test_open_pending_waits(self) -> None:
        """Open PR with check pending returns wait."""
        result = recovery_step.next_action(**_kw(pr_state="open", check="pending"))
        assert result == "wait"

    def test_open_failure_parks(self) -> None:
        """Open PR with check failure returns park."""
        result = recovery_step.next_action(**_kw(pr_state="open", check="failure"))
        assert result == "park"

    def test_open_success_ready(self) -> None:
        """Open PR with check success returns ready."""
        result = recovery_step.next_action(**_kw(pr_state="open", check="success"))
        assert result == "ready"


class TestClosedPR:
    """A closed unmerged PR returns park."""

    def test_closed_pr_parks(self) -> None:
        """Closed PR returns park."""
        result = recovery_step.next_action(**_kw(pr_state="closed"))
        assert result == "park"


class TestMergedPR:
    """A verified merged PR returns record."""

    def test_merged_returns_record(self) -> None:
        """Merged PR returns record even if base moved after merge."""
        result = recovery_step.next_action(
            head_matches=False,
            tree_matches=True,
            pr_state="merged",
            check="success",
            merged_sha=VALID_SHA,
        )
        assert result == "record"

    def test_merged_idempotent(self) -> None:
        """Already-merged receipt is idempotent."""
        result1 = recovery_step.next_action(**_kw(pr_state="merged", merged_sha=VALID_SHA))
        result2 = recovery_step.next_action(**_kw(pr_state="merged", merged_sha=VALID_SHA))
        assert result1 == "record"
        assert result2 == "record"


class TestChangedBase:
    """If the original main head no longer matches, return refresh."""

    @pytest.mark.parametrize(
        "pr_state,check,sha",
        [
            ("missing", "pending", None),
            ("open", "success", None),
            ("open", "failure", None),
            ("closed", "pending", None),
        ],
    )
    def test_changed_base_refreshes(self, pr_state: str, check: str, sha: str | None) -> None:
        """Changed base during review returns refresh."""
        result = recovery_step.next_action(
            head_matches=False,
            tree_matches=True,
            pr_state=pr_state,
            check=check,
            merged_sha=sha,
        )
        assert result == "refresh"


class TestInvalidInputs:
    """Invalid values, non-bool flags, or inconsistent merged_sha raise ValueError."""

    def test_non_bool_head_matches(self) -> None:
        """Non-bool head_matches raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(head_matches=1))

    def test_non_bool_tree_matches(self) -> None:
        """Non-bool tree_matches raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(tree_matches="yes"))

    def test_invalid_pr_state(self) -> None:
        """Invalid pr_state raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state="bogus"))

    def test_invalid_check(self) -> None:
        """Invalid check raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(check="bogus"))

    def test_merged_without_sha(self) -> None:
        """Merged PR without merged_sha raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state="merged", merged_sha=None))

    def test_non_merged_with_sha(self) -> None:
        """Non-merged PR with merged_sha raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state="open", merged_sha=VALID_SHA))

    def test_zero_sha_for_merged(self) -> None:
        """Zero SHA for merged PR raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state="merged", merged_sha=ZERO_SHA))

    def test_short_sha_for_merged(self) -> None:
        """Short SHA for merged PR raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state="merged", merged_sha=SHORT_SHA))

    def test_uppercase_sha_for_merged(self) -> None:
        """Uppercase SHA for merged PR raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state="merged", merged_sha=UPPER_SHA))
