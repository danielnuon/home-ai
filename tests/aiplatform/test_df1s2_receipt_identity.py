"""Tests for _validate_merged_sha edge cases in recovery_step.

Verifies that next_action raises ValueError for invalid merged_sha values
when pr_state is "merged", and returns "record" for valid inputs.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
recovery_step = __import__("importlib").import_module("recovery_step")

VALID_SHA = "a" * 40
ZERO_SHA = "0" * 40
UPPER_SHA = "A" * 40


def _merged_kw(**overrides: object) -> dict:
    """Merge defaults for merged-pr next_action calls."""
    return {
        "head_matches": True,
        "tree_matches": True,
        "pr_state": "merged",
        "check": "success",
        "merged_sha": None,
        **overrides,
    }


class TestValidMergedSha:
    """Valid merged_sha returns record."""

    def test_valid_sha_returns_record(self) -> None:
        """A valid 40-char lowercase hex SHA returns record."""
        result = recovery_step.next_action(**_merged_kw(merged_sha=VALID_SHA))
        assert result == "record"


class TestNonStringMergedSha:
    """Non-string merged_sha values raise ValueError for merged PR."""

    @pytest.mark.parametrize(
        "value",
        [
            True,
            1,
            {},
            [],
        ],
    )
    def test_non_string_raises_value_error(self, value: object) -> None:
        """Non-string merged_sha raises ValueError, not TypeError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_merged_kw(merged_sha=value))


class TestTrailingWhitespace:
    """Trailing whitespace in merged_sha raises ValueError."""

    @pytest.mark.parametrize(
        "value",
        [
            "a" * 40 + "\n",
            "a" * 40 + " ",
            "a" * 40 + "\r",
        ],
    )
    def test_trailing_whitespace_raises_value_error(self, value: str) -> None:
        """Trailing newline, space, or CR in merged_sha raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_merged_kw(merged_sha=value))


class TestInvalidShaFormats:
    """Invalid SHA formats raise ValueError."""

    def test_uppercase_sha_raises_value_error(self) -> None:
        """Uppercase hex SHA raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_merged_kw(merged_sha=UPPER_SHA))

    def test_zero_sha_raises_value_error(self) -> None:
        """Zero SHA raises ValueError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_merged_kw(merged_sha=ZERO_SHA))

    def test_none_raises_value_error(self) -> None:
        """None merged_sha raises ValueError for merged PR."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_merged_kw(merged_sha=None))
