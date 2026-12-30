"""Tests for recovery_plan.request_text: public-safe recovery metadata."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

recovery_plan = importlib.import_module("recovery_plan")


_HEAD = "abcdef0123456789abcdef0123456789abcdef01"
_COMMIT_1 = "abcdef0123456789abcdef0123456789abcdef01"
_COMMIT_2 = "fedcba9876543210fedcba9876543210fedcba98"
_COMMIT_3 = "111111111111111111111111111111111111111a"


class TestRequestTextValid:
    """Test the happy path for request_text."""

    def test_single_commit(self) -> None:
        """A single commit equal to head produces correct output."""
        branch, title, body = recovery_plan.request_text(_HEAD, [_HEAD])
        assert branch == f"local/recover-{_HEAD}"
        assert title == f"Factory recovery for {_HEAD[:12]}"
        assert body == "Proposed rollback of factory commits\n- " + _HEAD + "\n"

    def test_multiple_commits(self) -> None:
        """Multiple commits produce one line per commit in supplied order."""
        commits = [_HEAD, _COMMIT_2, _COMMIT_3]
        branch, title, body = recovery_plan.request_text(_HEAD, commits)
        assert branch == f"local/recover-{_HEAD}"
        assert title == f"Factory recovery for {_HEAD[:12]}"
        expected_body = (
            f"Proposed rollback of factory commits\n- {_HEAD}\n- {_COMMIT_2}\n- {_COMMIT_3}\n"
        )
        assert body == expected_body

    def test_single_use_iterator(self) -> None:
        """A generator is consumed exactly once."""
        commits = [_HEAD, _COMMIT_2]
        branch, title, _body = recovery_plan.request_text(_HEAD, iter(commits))
        assert branch == f"local/recover-{_HEAD}"
        assert title == f"Factory recovery for {_HEAD[:12]}"


class TestRequestTextEmpty:
    """Test empty list edge case."""

    def test_empty_list_raises(self) -> None:
        """An empty list raises ValueError."""
        with pytest.raises(ValueError):
            recovery_plan.request_text(_HEAD, [])


class TestRequestTextDuplicateSha:
    """Test duplicate SHA edge case."""

    def test_duplicate_raises(self) -> None:
        """Duplicate SHAs raise ValueError."""
        with pytest.raises(ValueError):
            recovery_plan.request_text(_HEAD, [_HEAD, _HEAD])


class TestRequestTextWrongOrder:
    """Test wrong order edge case (first entry != head)."""

    def test_first_not_head_raises(self) -> None:
        """When first entry does not equal head, ValueError is raised."""
        with pytest.raises(ValueError):
            recovery_plan.request_text(_HEAD, [_COMMIT_2, _HEAD])


class TestRequestTextBadCharacters:
    """Test bad characters edge case."""

    def test_uppercase_raises(self) -> None:
        """Uppercase hex digits raise ValueError."""
        bad = _HEAD.upper()
        with pytest.raises(ValueError):
            recovery_plan.request_text(bad, [bad])

    def test_bad_chars_raises(self) -> None:
        """Non-hex characters raise ValueError."""
        bad = "zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz"
        with pytest.raises(ValueError):
            recovery_plan.request_text(_HEAD, [bad])


class TestRequestTextAllZero:
    """Test all-zero SHA edge case."""

    def test_all_zero_raises(self) -> None:
        """All-zero 40-char SHA raises ValueError."""
        zero_sha = "0" * 40
        with pytest.raises(ValueError):
            recovery_plan.request_text(zero_sha, [zero_sha])


class TestRequestTextBool:
    """Test bool member edge case."""

    def test_bool_raises(self) -> None:
        """A bool member in commits raises ValueError."""
        with pytest.raises(ValueError):
            recovery_plan.request_text(_HEAD, [True])

    def test_bool_false_raises(self) -> None:
        """False as a commit entry raises ValueError."""
        with pytest.raises(ValueError):
            recovery_plan.request_text(_HEAD, [False])


class TestRequestTextErrorFreeOfInput:
    """Test that the error message is fixed and free of supplied text."""

    def test_error_message_is_fixed(self) -> None:
        """The ValueError message must not contain any input data."""
        err = recovery_plan._INVALID_COMMIT
        assert err not in _HEAD
        assert err not in _COMMIT_2
        assert err not in _COMMIT_3
        assert err not in "zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz"
