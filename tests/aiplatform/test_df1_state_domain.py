"""Tests for unhashable and non-string pr_state/check inputs.

Verifies that _validate_args raises ValueError for list, dict, bool,
and None pr_state/check before any membership test, and that a valid
open PR with a success check returns the correct action.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
recovery_step = __import__("importlib").import_module("recovery_step")

_DEFAULT_KW = {
    "head_matches": True,
    "tree_matches": True,
    "pr_state": "missing",
    "check": "pending",
    "merged_sha": None,
}


def _kw(**overrides: object) -> dict:
    """Merge defaults with overrides for a next_action call."""
    return {**_DEFAULT_KW, **overrides}


class TestUnhashablePrState:
    """Non-string pr_state inputs must raise ValueError, not TypeError."""

    def test_list_pr_state_raises_value_error(self) -> None:
        """A list pr_state raises ValueError instead of TypeError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state=["open"]))

    def test_dict_pr_state_raises_value_error(self) -> None:
        """A dict pr_state raises ValueError instead of TypeError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state={"state": "open"}))

    def test_bool_pr_state_raises_value_error(self) -> None:
        """A bool pr_state raises ValueError instead of TypeError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state=True))

    def test_none_pr_state_raises_value_error(self) -> None:
        """A None pr_state raises ValueError instead of TypeError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(pr_state=None))


class TestUnhashableCheck:
    """Non-string check inputs must raise ValueError, not TypeError."""

    def test_list_check_raises_value_error(self) -> None:
        """A list check raises ValueError instead of TypeError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(check=["success"]))

    def test_dict_check_raises_value_error(self) -> None:
        """A dict check raises ValueError instead of TypeError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(check={"status": "success"}))

    def test_bool_check_raises_value_error(self) -> None:
        """A bool check raises ValueError instead of TypeError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(check=False))

    def test_none_check_raises_value_error(self) -> None:
        """A None check raises ValueError instead of TypeError."""
        with pytest.raises(ValueError):
            recovery_step.next_action(**_kw(check=None))


class TestValidOpenPrWithSuccess:
    """A valid open PR with a success check returns ready."""

    def test_open_pr_with_success_check_returns_ready(self) -> None:
        """An open PR with a green (success) check returns ready."""
        result = recovery_step.next_action(
            head_matches=True,
            tree_matches=True,
            pr_state="open",
            check="success",
            merged_sha=None,
        )
        assert result == "ready"
