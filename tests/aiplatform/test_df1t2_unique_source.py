"""Tests for source record validation in recovery_ledger.marked.

Validates that duplicate SHA, duplicate item, repeated identical rows,
ambiguous unrelated rows, non-string sha/item, whitespace identity,
unhashable item, and int reverted are all rejected.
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


class TestSourceValidation:
    """Validate source records before building lookup sets."""

    def test_duplicate_sha_rejected(self) -> None:
        """Duplicate SHA in source merges raises ValueError."""
        merges = [
            _make_record("good", "good-item"),
            _make_record("aaa", "item1"),
            _make_record("aaa", "item2"),
        ]
        targets = [("good", "good-item")]
        with pytest.raises(ValueError, match=r"^Invalid source record$"):
            recovery_ledger.marked(merges, targets)

    def test_duplicate_item_rejected(self) -> None:
        """Duplicate item in source merges raises ValueError."""
        merges = [
            _make_record("good", "good-item"),
            _make_record("aaa", "item1"),
            _make_record("bbb", "item1"),
        ]
        targets = [("good", "good-item")]
        with pytest.raises(ValueError, match=r"^Invalid source record$"):
            recovery_ledger.marked(merges, targets)

    def test_repeated_identical_row_rejected(self) -> None:
        """Repeated identical row in source merges raises ValueError."""
        rec = _make_record("aaa", "item1")
        merges = [rec, rec]
        targets = [("good", "good-item")]
        with pytest.raises(ValueError, match=r"^Invalid source record$"):
            recovery_ledger.marked(merges, targets)

    def test_ambiguous_unrelated_row_rejected(self) -> None:
        """Ambiguous unrelated row raises ValueError."""
        merges = [
            _make_record("aaa", "item1"),
            _make_record("aaa", "item2"),
        ]
        targets = [("good", "good-item")]
        with pytest.raises(ValueError, match=r"^Invalid source record$"):
            recovery_ledger.marked(merges, targets)

    def test_non_string_sha_rejected(self) -> None:
        """Non-string sha in source record raises ValueError."""
        rec = merge_policy.MergeRecord(
            sha=123,
            item="item1",
            risk="R1",
            owner_tapped=False,
            reverted=False,
            escape=False,
        )
        merges = [rec]
        targets = []
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, targets)

    def test_non_string_item_rejected(self) -> None:
        """Non-string item in source record raises ValueError."""
        rec = merge_policy.MergeRecord(
            sha="aaa",
            item=42,
            risk="R1",
            owner_tapped=False,
            reverted=False,
            escape=False,
        )
        merges = [rec]
        targets = []
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, targets)

    def test_whitespace_sha_rejected(self) -> None:
        """Whitespace-only sha is rejected as blank."""
        rec = merge_policy.MergeRecord(
            sha="   ",
            item="item1",
            risk="R1",
            owner_tapped=False,
            reverted=False,
            escape=False,
        )
        merges = [rec]
        targets = []
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, targets)

    def test_whitespace_item_rejected(self) -> None:
        """Whitespace-only item is rejected as blank."""
        rec = merge_policy.MergeRecord(
            sha="aaa",
            item="  ",
            risk="R1",
            owner_tapped=False,
            reverted=False,
            escape=False,
        )
        merges = [rec]
        targets = []
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, targets)

    def test_unhashable_item_rejected(self) -> None:
        """Unhashable item in source record raises ValueError."""
        rec = merge_policy.MergeRecord(
            sha="aaa",
            item=["list_item"],
            risk="R1",
            owner_tapped=False,
            reverted=False,
            escape=False,
        )
        merges = [rec]
        targets = []
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, targets)

    def test_int_reverted_rejected(self) -> None:
        """int reverted value is rejected (must be bool)."""
        rec = merge_policy.MergeRecord(
            sha="aaa",
            item="item1",
            risk="R1",
            owner_tapped=False,
            reverted=1,
            escape=False,
        )
        merges = [rec]
        targets = []
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, targets)

    def test_empty_sha_rejected(self) -> None:
        """Empty string sha is rejected as blank."""
        rec = merge_policy.MergeRecord(
            sha="",
            item="item1",
            risk="R1",
            owner_tapped=False,
            reverted=False,
            escape=False,
        )
        merges = [rec]
        targets = []
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, targets)

    def test_empty_item_rejected(self) -> None:
        """Empty string item is rejected as blank."""
        rec = merge_policy.MergeRecord(
            sha="aaa",
            item="",
            risk="R1",
            owner_tapped=False,
            reverted=False,
            escape=False,
        )
        merges = [rec]
        targets = []
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, targets)

    def test_short_fixture_identifiers_accepted(self) -> None:
        """Short fixture identifiers are accepted."""
        merges = [
            _make_record("a", "x"),
            _make_record("b", "y"),
        ]
        targets = [("a", "x")]
        result = recovery_ledger.marked(merges, targets)
        assert len(result) == 2
        assert result[0].reverted is True
        assert result[1].reverted is False

    def test_generators_as_inputs(self) -> None:
        """Generators for merges and targets work correctly."""

        def merge_gen():
            yield _make_record("aaa", "item1")
            yield _make_record("bbb", "item2")

        def target_gen():
            yield ("bbb", "item2")

        result = recovery_ledger.marked(merge_gen(), target_gen())
        assert len(result) == 2
        assert result[0].reverted is False
        assert result[1].reverted is True

    def test_no_marker_in_messages(self) -> None:
        """ValueError messages contain no marker strings."""
        rec = merge_policy.MergeRecord(
            sha="secret-sha",
            item="secret-item",
            risk="R1",
            owner_tapped=False,
            reverted=False,
            escape=False,
        )
        merges = [rec, rec]
        targets = [("good", "good-item")]
        with pytest.raises(ValueError) as exc_info:
            recovery_ledger.marked(merges, targets)
        msg = str(exc_info.value)
        assert "secret-sha" not in msg
        assert "secret-item" not in msg

    def test_untouched_input(self) -> None:
        """Original merges list is not mutated."""
        rec = _make_record("aaa", "item1")
        merges = [rec]
        targets = [("aaa", "item1")]
        original_sha = rec.sha
        recovery_ledger.marked(merges, targets)
        assert merges[0].sha == original_sha
        assert merges[0].reverted is False

    def test_valid_merges_with_no_targets(self) -> None:
        """Valid merges with empty targets raises empty target error."""
        merges = [
            _make_record("aaa", "item1"),
            _make_record("bbb", "item2"),
        ]
        targets = []
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, targets)

    def test_target_type_validation(self) -> None:
        """Target cases with valid record plus bad target raise ValueError."""
        merges = [
            _make_record("aaa", "item1"),
        ]
        int_sha = (1, "item1")
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, [int_sha])
        int_item = ("aaa", 1)
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, [int_item])
        list_sha = (["aaa"], "item1")
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, [list_sha])
        unknown = ("zzz", "item1")
        with pytest.raises(ValueError):
            recovery_ledger.marked(merges, [unknown])
