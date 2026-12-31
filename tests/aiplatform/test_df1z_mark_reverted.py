"""Tests for the recovery_ledger.marked projection function.

Tests offline marking of reverted receipts after recovery confirmation.
"""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
recovery_ledger = importlib.import_module("recovery_ledger")

import merge_policy


def _make_record(
    sha: str,
    item: str,
    risk: str = "R1",
    owner_tapped: bool = False,
    reverted: bool = False,
    escape: bool = False,
) -> merge_policy.MergeRecord:
    """Create a MergeRecord for testing."""
    return merge_policy.MergeRecord(
        sha=sha,
        item=item,
        risk=risk,
        owner_tapped=owner_tapped,
        reverted=reverted,
        escape=escape,
    )


class TestMarkedBasic:
    """Basic functionality tests for marked()."""

    def test_marks_target_as_reverted(self) -> None:
        """Mark a single target and verify reverted flag."""
        merges = [
            _make_record("aaa", "item1"),
            _make_record("bbb", "item2"),
            _make_record("ccc", "item3"),
        ]
        targets = [("bbb", "item2")]
        result = recovery_ledger.marked(merges, targets)
        assert result[0].reverted is False
        assert result[1].reverted is True
        assert result[2].reverted is False
        assert result[0].sha == "aaa"
        assert result[1].sha == "bbb"
        assert result[2].sha == "ccc"

    def test_preserves_all_fields_except_reverted(self) -> None:
        """All other fields remain unchanged on marked records."""
        rec = _make_record("bbb", "item2", risk="R0", owner_tapped=True, escape=True)
        merges = [rec]
        targets = [("bbb", "item2")]
        result = recovery_ledger.marked(merges, targets)
        assert result[0].risk == "R0"
        assert result[0].owner_tapped is True
        assert result[0].escape is True
        assert result[0].reverted is True

    def test_already_reverted_stays_reverted(self) -> None:
        """Already reverted targets remain reverted."""
        rec = _make_record("bbb", "item2", reverted=True)
        merges = [rec]
        targets = [("bbb", "item2")]
        result = recovery_ledger.marked(merges, targets)
        assert result[0].reverted is True

    def test_empty_target_list_raises(self) -> None:
        """Reject empty target list."""
        merges = [_make_record("aaa", "item1")]
        with pytest.raises(ValueError, match="Empty"):
            recovery_ledger.marked(merges, [])

    def test_duplicate_sha_in_targets_raises(self) -> None:
        """Reject duplicate sha in targets."""
        merges = [_make_record("aaa", "item1")]
        targets = [("aaa", "item1"), ("aaa", "item2")]
        with pytest.raises(ValueError, match="Duplicate sha"):
            recovery_ledger.marked(merges, targets)

    def test_duplicate_item_in_targets_raises(self) -> None:
        """Reject duplicate item in targets."""
        merges = [_make_record("aaa", "item1")]
        targets = [("aaa", "item1"), ("bbb", "item1")]
        with pytest.raises(ValueError, match="Duplicate item"):
            recovery_ledger.marked(merges, targets)

    def test_unknown_identity_raises(self) -> None:
        """Reject unknown (sha, item) pair."""
        merges = [_make_record("aaa", "item1")]
        targets = [("zzz", "itemX")]
        with pytest.raises(ValueError, match="Unknown identity"):
            recovery_ledger.marked(merges, targets)

    def test_partial_identity_raises(self) -> None:
        """Reject partial identity where sha exists but item doesn't."""
        merges = [_make_record("aaa", "item1")]
        targets = [("aaa", "itemX")]
        with pytest.raises(ValueError, match="Partial identity"):
            recovery_ledger.marked(merges, targets)

    def test_mismatched_identity_raises(self) -> None:
        """Reject mismatched identity where sha and item exist separately."""
        merges = [
            _make_record("aaa", "item1"),
            _make_record("bbb", "item2"),
        ]
        targets = [("aaa", "item2")]
        with pytest.raises(ValueError, match="Mismatched identity"):
            recovery_ledger.marked(merges, targets)

    def test_malformed_pair_raises(self) -> None:
        """Reject non-tuple target pairs."""
        merges = [_make_record("aaa", "item1")]
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, [("aaa", "item1", "extra")])

    def test_malformed_pair_list_raises(self) -> None:
        """Reject non-tuple target pairs like lists."""
        merges = [_make_record("aaa", "item1")]
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, [["aaa", "item1"]])

    def test_malformed_pair_single_raises(self) -> None:
        """Reject single-element target pairs."""
        merges = [_make_record("aaa", "item1")]
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, [("aaa",)])

    def test_interleaved_owner_entries(self) -> None:
        """Interleaved owner-tapped entries preserved correctly."""
        merges = [
            _make_record("aaa", "item1", owner_tapped=True),
            _make_record("bbb", "item2", owner_tapped=False),
            _make_record("ccc", "item3", owner_tapped=True),
        ]
        targets = [("bbb", "item2")]
        result = recovery_ledger.marked(merges, targets)
        assert result[0].owner_tapped is True
        assert result[0].reverted is False
        assert result[1].owner_tapped is False
        assert result[1].reverted is True
        assert result[2].owner_tapped is True
        assert result[2].reverted is False

    def test_separate_escape_flag_preserved(self) -> None:
        """Escape flag preserved on marked records."""
        rec = _make_record("bbb", "item2", escape=True)
        merges = [rec]
        targets = [("bbb", "item2")]
        result = recovery_ledger.marked(merges, targets)
        assert result[0].escape is True
        assert result[0].reverted is True

    def test_two_targets_out_of_ledger_order(self) -> None:
        """Two targets specified out of ledger order still work."""
        merges = [
            _make_record("aaa", "item1"),
            _make_record("bbb", "item2"),
            _make_record("ccc", "item3"),
        ]
        # Targets out of order relative to ledger
        targets = [("ccc", "item3"), ("aaa", "item1")]
        result = recovery_ledger.marked(merges, targets)
        assert result[0].reverted is True
        assert result[1].reverted is False
        assert result[2].reverted is True

    def test_generators_as_inputs(self) -> None:
        """Generators as inputs are consumed correctly."""

        def merge_gen():
            yield _make_record("aaa", "item1")
            yield _make_record("bbb", "item2")

        def target_gen():
            yield ("bbb", "item2")

        result = recovery_ledger.marked(merge_gen(), target_gen())
        assert len(result) == 2
        assert result[0].reverted is False
        assert result[1].reverted is True

    def test_returns_immutables(self) -> None:
        """Returns use dataclasses.replace so originals are untouched."""
        rec = _make_record("bbb", "item2")
        merges = [rec]
        targets = [("bbb", "item2")]
        original_reverted = rec.reverted
        result = recovery_ledger.marked(merges, targets)
        assert rec.reverted is original_reverted
        assert result[0].reverted is True

    def test_preserves_order(self) -> None:
        """Original merge order is preserved."""
        merges = [
            _make_record("a", "i1"),
            _make_record("b", "i2"),
            _make_record("c", "i3"),
            _make_record("d", "i4"),
        ]
        targets = [("c", "i3"), ("a", "i1")]
        result = recovery_ledger.marked(merges, targets)
        assert [r.sha for r in result] == ["a", "b", "c", "d"]
        assert [r.item for r in result] == ["i1", "i2", "i3", "i4"]


class TestBrakeEngagement:
    """Test that a newly marked R1 record engages the brake."""

    def test_newly_marked_r1_triggers_brake(self) -> None:
        """With sufficient seed scores, a newly marked R1 record must engage brake."""
        import merge_policy as mp

        rec = _make_record(
            sha="deadbee",
            item="critical",
            risk="R1",
            owner_tapped=False,
            reverted=False,
            escape=False,
        )
        merges = [rec]
        targets = [("deadbee", "critical")]
        marked_merges = recovery_ledger.marked(merges, targets)

        # Generate sufficient seed scores (all caught = True)
        seeded = [True] * 15

        # The brake should engage because the R1 record is now reverted
        braked, reason = mp.brake(marked_merges, seeded)
        assert braked is True
        assert "deadbee" in reason or "reverted" in reason
