"""Tests for recovery_plan: blank item id rejection and duplicate messages.

Verifies that whitespace-only, non-string, and empty item ids raise
ValueError("blank item id"), that duplicate SHA/item-id errors contain
no synthetic marker text, and that valid cases still pass.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

recovery_plan = importlib.import_module("recovery_plan")
from merge_policy import MergeRecord

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _sha(n: int) -> str:
    """Return a 40-hex SHA from *n*."""
    return format(n, "040x")


def _rec(
    sha: str,
    item: str,
    risk: str = "low",
    owner_tapped: bool = False,
    reverted: bool = False,
    escape: bool = False,
) -> MergeRecord:
    """Build a MergeRecord."""
    return MergeRecord(
        sha=sha,
        item=item,
        risk=risk,
        owner_tapped=owner_tapped,
        reverted=reverted,
        escape=escape,
    )


# Three connected SHAs (oldest first in the chain):
SHA_A = _sha(0xABCDEF01)  # oldest
SHA_B = _sha(0xABCDEF02)  # middle
SHA_C = _sha(0xABCDEF03)  # newest (head)

HEAD_GREEN = [
    (SHA_C, SHA_B, "green"),
]

# ---------------------------------------------------------------------------
# Blank item id tests
# ---------------------------------------------------------------------------


class TestBlankItemIdRejection:
    """Empty, whitespace-only, and non-string item ids must be rejected."""

    def test_empty_string_rejected(self) -> None:
        """An empty string item raises ValueError."""
        merges = [_rec(SHA_A, "")]
        with pytest.raises(ValueError, match="blank item id"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)

    def test_spaces_rejected(self) -> None:
        """A whitespace-only string item raises ValueError."""
        merges = [_rec(SHA_A, "   ")]
        with pytest.raises(ValueError, match="blank item id"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)

    def test_tabs_rejected(self) -> None:
        """A tab-only string item raises ValueError."""
        merges = [_rec(SHA_A, "\t\t")]
        with pytest.raises(ValueError, match="blank item id"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)

    def test_newlines_rejected(self) -> None:
        """A newline-only string item raises ValueError."""
        merges = [_rec(SHA_A, "\n")]
        with pytest.raises(ValueError, match="blank item id"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)

    def test_mixed_whitespace_rejected(self) -> None:
        """Mixed whitespace (space + tab) raises ValueError."""
        merges = [_rec(SHA_A, " \t ")]
        with pytest.raises(ValueError, match="blank item id"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)

    def test_int_item_rejected(self) -> None:
        """An integer item raises ValueError."""
        merges = [_rec(SHA_A, 42)]  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="blank item id"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)

    def test_none_item_rejected(self) -> None:
        """A None item raises ValueError."""
        merges = [_rec(SHA_A, None)]  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="blank item id"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)

    def test_float_item_rejected(self) -> None:
        """A float item raises ValueError."""
        merges = [_rec(SHA_A, 3.14)]  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="blank item id"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)


# ---------------------------------------------------------------------------
# Duplicate error message tests
# ---------------------------------------------------------------------------


class TestDuplicateMessages:
    """Duplicate errors must not expose raw input or synthetic markers."""

    def test_duplicate_sha_no_marker(self) -> None:
        """Duplicate SHA error must not contain the SHA value."""
        sha_dup = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        merges = [
            _rec(sha_dup, "item-a"),
            _rec(sha_dup, "item-b"),
        ]
        with pytest.raises(ValueError, match="duplicate commit SHA"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)

    def test_duplicate_sha_message_fixed(self) -> None:
        """Duplicate SHA error message is a fixed string."""
        sha_dup = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
        merges = [
            _rec(sha_dup, "item-a"),
            _rec(sha_dup, "item-b"),
        ]
        with pytest.raises(ValueError) as exc_info:
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)
        assert str(exc_info.value) == "duplicate commit SHA"

    def test_duplicate_item_no_marker(self) -> None:
        """Duplicate item id error must not contain the item value."""
        merges = [
            _rec(SHA_A, "same-id"),
            _rec(SHA_B, "same-id"),
        ]
        with pytest.raises(ValueError, match="duplicate item id"):
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)

    def test_duplicate_item_message_fixed(self) -> None:
        """Duplicate item id error message is a fixed string."""
        merges = [
            _rec(SHA_A, "same-id"),
            _rec(SHA_B, "same-id"),
        ]
        with pytest.raises(ValueError) as exc_info:
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)
        assert str(exc_info.value) == "duplicate item id"

    def test_no_synthetic_marker_in_sha_error(self) -> None:
        """The SHA must not appear anywhere in the error message."""
        sha_dup = "cccccccccccccccccccccccccccccccccccccccc"
        merges = [
            _rec(sha_dup, "item-a"),
            _rec(sha_dup, "item-b"),
        ]
        with pytest.raises(ValueError) as exc_info:
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)
        assert sha_dup not in str(exc_info.value)

    def test_no_synthetic_marker_in_item_error(self) -> None:
        """The item id must not appear anywhere in the error message."""
        merges = [
            _rec(SHA_A, "my-secret-id"),
            _rec(SHA_B, "my-secret-id"),
        ]
        with pytest.raises(ValueError) as exc_info:
            recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)
        assert "my-secret-id" not in str(exc_info.value)


# ---------------------------------------------------------------------------
# Valid cases still pass
# ---------------------------------------------------------------------------


class TestValidCasesStillPass:
    """Original valid cases must continue to work."""

    def test_single_valid_item(self) -> None:
        """A single valid item passes."""
        merges = [_rec(SHA_A, "valid-item")]
        result = recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)
        assert result == ("healthy", ())

    def test_multiple_valid_items(self) -> None:
        """Multiple valid items pass."""
        merges = [
            _rec(SHA_A, "item-a"),
            _rec(SHA_B, "item-b"),
        ]
        result = recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)
        assert result == ("healthy", ())

    def test_normal_case_still_works(self) -> None:
        """The original normal case from test_df1e still works."""
        merges = [
            _rec(SHA_A, "item-a"),
            _rec(SHA_B, "item-b"),
            _rec(SHA_C, "item-c"),
        ]
        result = recovery_plan.recovery_plan(HEAD_GREEN, SHA_C, merges)
        assert result == ("healthy", ())
