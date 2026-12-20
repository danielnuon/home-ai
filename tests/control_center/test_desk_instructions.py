"""Tests for desk instructions: trusted values from impact, never from stale release data."""

from typing import Any

import aiplatform.release.impact
from control_center.backends.gate.releases import available_update


def _make_data(
    *,
    commit: str = "a" * 40,
    desk_only: list[str] | None = None,
    desk_command: str = "misleading command",
    desk_account: str = "misleading account",
    desk_recovery: str = "misleading recovery",
) -> dict[str, Any]:
    """A synthetic update dict with intentionally wrong desk values."""
    return {
        "update": {
            "commit": commit,
            "version": "2026.12.4",
            "desk_only": desk_only or ["config/policy.yaml"],
            "desk_command": desk_command,
            "desk_account": desk_account,
            "desk_recovery": desk_recovery,
        }
    }


def test_desk_command_from_impact_not_input() -> None:
    """The view returns impact.DESK_COMMAND, never the incoming desk_command."""
    data = _make_data(
        desk_command="rm -rf /",
        desk_account="evil",
        desk_recovery="git reset --hard",
    )
    result = available_update(data)
    assert result is not None
    assert result.desk_command == aiplatform.release.impact.DESK_COMMAND
    assert result.desk_command != "rm -rf /"


def test_desk_account_mentions_deskadmin_and_owner() -> None:
    """DESK_ACCOUNT mentions deskadmin and owner."""
    account = aiplatform.release.impact.DESK_ACCOUNT
    assert "deskadmin" in account
    assert "owner" in account


def test_desk_command_is_one_line() -> None:
    """DESK_COMMAND is a single line."""
    cmd = aiplatform.release.impact.DESK_COMMAND
    assert "\n" not in cmd


def test_desk_command_sequence() -> None:
    """The command verifies clean checkout, main branch, fetches origin main with --ff-only.

    Then runs install.sh.
    """
    cmd = aiplatform.release.impact.DESK_COMMAND
    assert "status --porcelain" in cmd
    assert "branch --show-current" in cmd
    assert "fetch" in cmd
    assert "--ff-only" in cmd
    assert "install.sh" in cmd


def test_desk_command_no_forced_reset() -> None:
    """The command must not suggest a hard reset, stash, git clean or force."""
    cmd = aiplatform.release.impact.DESK_COMMAND
    for forbidden in ("reset --hard", "stash", "git clean", "force"):
        assert forbidden not in cmd


def test_desk_recovery_preserves_local_work() -> None:
    """DESK_RECOVERY preserves local work and does not suggest destructive operations."""
    recovery = aiplatform.release.impact.DESK_RECOVERY
    for forbidden in ("reset --hard", "stash", "git clean", "force"):
        assert forbidden not in recovery
    assert "local" in recovery.lower() or "work" in recovery.lower()
