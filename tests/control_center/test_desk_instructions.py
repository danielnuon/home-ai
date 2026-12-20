"""Tests for desk instructions: trusted values from impact, never from stale release data."""

from typing import Any

import aiplatform.release.impact
from control_center.backends.gate.releases import available_update
from control_center.backends.mock.releases import _waiting


def _make_data(
    *,
    commit: object = "a" * 40,
    desk_only: list[str] | None = None,
    desk_command: str = "untrusted-command",
    desk_account: str = "untrusted-account",
    desk_recovery: str = "untrusted-recovery",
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
    """The view returns desk_command_for(commit), never the incoming desk_command."""
    data = _make_data(
        desk_command="untrusted-command",
        desk_account="untrusted-account",
        desk_recovery="untrusted-recovery",
    )
    result = available_update(data)
    assert result is not None
    assert result.desk_command == aiplatform.release.impact.desk_command_for("a" * 40)
    assert "a" * 40 in result.desk_command
    assert result.desk_command != "untrusted-command"


def test_desk_command_for_different_valid_id() -> None:
    """A different valid commit id produces a command with that id substituted."""
    data = _make_data(commit="b" * 40)
    result = available_update(data)
    assert result is not None
    assert result.desk_command == aiplatform.release.impact.desk_command_for("b" * 40)
    assert "b" * 40 in result.desk_command


def test_desk_command_invalid_id_no_fallback() -> None:
    """An invalid id with a trailing newline produces no desk command."""
    data = _make_data(commit="a" * 40 + "\n")
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_desk_account_from_impact_not_input() -> None:
    """The view returns impact.DESK_ACCOUNT, never the incoming desk_account."""
    data = _make_data(
        desk_command="untrusted-command",
        desk_account="untrusted-account",
        desk_recovery="untrusted-recovery",
    )
    result = available_update(data)
    assert result is not None
    assert result.desk_account == aiplatform.release.impact.DESK_ACCOUNT
    assert result.desk_account != "untrusted-account"


def test_desk_account_mentions_deskadmin_and_owner() -> None:
    """DESK_ACCOUNT mentions deskadmin and owner."""
    account = aiplatform.release.impact.DESK_ACCOUNT
    assert "deskadmin" in account
    assert "owner" in account


def test_desk_recovery_from_impact_not_input() -> None:
    """The view returns impact.DESK_RECOVERY, never the incoming desk_recovery."""
    data = _make_data(
        desk_command="untrusted-command",
        desk_account="untrusted-account",
        desk_recovery="untrusted-recovery",
    )
    result = available_update(data)
    assert result is not None
    assert result.desk_recovery == aiplatform.release.impact.DESK_RECOVERY
    assert result.desk_recovery != "untrusted-recovery"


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


def test_desk_command_ordering() -> None:
    """Command ordering: clean and branch checks precede fetch.

    Fast-forward precedes install, FETCH_HEAD and HEAD are compared before install.
    """
    cmd = aiplatform.release.impact.DESK_COMMAND
    clean_pos = cmd.index("status --porcelain")
    branch_pos = cmd.index("branch --show-current")
    fetch_pos = cmd.index("fetch")
    ff_pos = cmd.index("--ff-only")
    install_pos = cmd.index("install.sh")
    fetch_head_pos = cmd.index("FETCH_HEAD")
    head_pos = cmd.index("HEAD")

    assert clean_pos < fetch_pos
    assert branch_pos < fetch_pos
    assert ff_pos < install_pos
    assert fetch_head_pos < install_pos
    assert head_pos < install_pos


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


def test_mock_waiting_uses_same_fields() -> None:
    """mock._waiting uses the same three desk fields as impact constants."""
    waiting = _waiting()
    assert waiting.desk_command == aiplatform.release.impact.DESK_COMMAND
    assert waiting.desk_account == aiplatform.release.impact.DESK_ACCOUNT
    assert waiting.desk_recovery == aiplatform.release.impact.DESK_RECOVERY


def test_desk_command_none_commit() -> None:
    """A None commit value produces no desk command."""
    data = _make_data(commit=None)
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_desk_command_list_commit() -> None:
    """A list commit value produces no desk command."""
    data = _make_data(commit=["a"] * 40)
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_desk_command_dict_commit() -> None:
    """A dict commit value produces no desk command."""
    data = _make_data(commit={"ref": "a" * 40})
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_desk_command_forty_digit_string() -> None:
    """A real forty-character string of digits is a valid control and produces a command."""
    data = _make_data(commit="1" * 40)
    result = available_update(data)
    assert result is not None
    assert result.desk_command == aiplatform.release.impact.desk_command_for("1" * 40)
    assert "1" * 40 in result.desk_command


def test_desk_command_forty_digit_int() -> None:
    """A 40-digit integer commit produces no desk command."""
    data = _make_data(commit=int("3" * 40))
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""
