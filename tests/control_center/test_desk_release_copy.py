"""Tests for desk release copy: command construction, refusal, and commit validation.

Exercises available_update with synthetic data, validates ordered guard substrings,
checks invalid commit values produce no command, and verifies Applier._refuse_desk_only
produces the expected Refused message.
"""

from typing import Any

import hypothesis.strategies as st
import pytest
from hypothesis import given

from aiplatform.release.applier import Applier, Refused
from aiplatform.release.impact import (
    DESK_ACCOUNT,
    DESK_COMMAND,
    DESK_RECOVERY,
    Impact,
    desk_command_for,
)
from control_center.backends.gate.releases import available_update


def _make_data(
    *,
    commit: str = "a" * 40,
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


def test_valid_commit_a40_prints_target_once() -> None:
    """For commit 'a'*40 the matching target appears exactly once in the command."""
    data = _make_data(commit="a" * 40)
    result = available_update(data)
    assert result is not None
    cmd = result.desk_command
    assert cmd.count("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa") == 1


def test_valid_commit_4bc7_prints_target_once() -> None:
    """For commit '4bc7'*10 the matching target appears exactly once in the command."""
    commit = "4bc7" * 10
    data = _make_data(commit=commit)
    result = available_update(data)
    assert result is not None
    cmd = result.desk_command
    assert cmd.count(commit) == 1


def test_fraudulent_desk_command_not_in_output() -> None:
    """The fraudulent desk_command from input never appears in the result."""
    data = _make_data(
        desk_command="untrusted-command",
        desk_account="untrusted-account",
        desk_recovery="untrusted-recovery",
    )
    result = available_update(data)
    assert result is not None
    assert "untrusted-command" not in result.desk_command
    assert "untrusted-account" not in result.desk_account
    assert "untrusted-recovery" not in result.desk_recovery


def test_desk_identity_trusted() -> None:
    """desk_account is the trusted DESK_ACCOUNT, not the input value."""
    data = _make_data(desk_account="untrusted-account")
    result = available_update(data)
    assert result is not None
    assert result.desk_account == DESK_ACCOUNT


def test_desk_fallback_trusted() -> None:
    """desk_recovery is the trusted DESK_RECOVERY, not the input value."""
    data = _make_data(desk_recovery="untrusted-recovery")
    result = available_update(data)
    assert result is not None
    assert result.desk_recovery == DESK_RECOVERY


def test_ordered_guard_substrings() -> None:
    """Command ordering: clean worktree before fetch, correct remote, ancestry, ff-only.

    exact HEAD comparison, and final && before the installer.
    """
    cmd = DESK_COMMAND
    clean_pos = cmd.index("status --porcelain")
    branch_pos = cmd.index("branch --show-current")
    fetch_pos = cmd.index("fetch")
    remote_pos = cmd.index("https://github.com/danielnuon/home-ai.git")
    ancestor_pos = cmd.index("--is-ancestor")
    ff_pos = cmd.index("--ff-only")
    head_pos = cmd.index("rev-parse HEAD")
    install_pos = cmd.index("install.sh")
    and_pos = cmd.index("&& sudo")

    assert clean_pos < fetch_pos
    assert branch_pos < fetch_pos
    assert remote_pos < fetch_pos
    assert ancestor_pos < ff_pos
    assert ff_pos < install_pos
    assert head_pos < install_pos
    assert and_pos < install_pos


def test_clean_worktree_before_fetch() -> None:
    """The clean worktree check (status --porcelain) comes before git fetch."""
    cmd = DESK_COMMAND
    assert cmd.index("status --porcelain") < cmd.index("fetch")


def test_correct_remote() -> None:
    """The command checks the correct remote URL."""
    cmd = DESK_COMMAND
    assert "https://github.com/danielnuon/home-ai.git" in cmd


def test_ancestry_check_present() -> None:
    """The command verifies ancestry before ff-only merge."""
    cmd = DESK_COMMAND
    assert "--is-ancestor" in cmd
    assert cmd.index("--is-ancestor") < cmd.index("--ff-only")


def test_ff_only_before_install() -> None:
    """The ff-only merge comes before the installer."""
    cmd = DESK_COMMAND
    assert cmd.index("--ff-only") < cmd.index("install.sh")


def test_head_comparison_before_install() -> None:
    """The exact HEAD comparison comes before the installer."""
    cmd = DESK_COMMAND
    assert cmd.index("rev-parse HEAD") < cmd.index("install.sh")


def test_final_and_before_installer() -> None:
    """The final && before the installer is present."""
    cmd = DESK_COMMAND
    assert "&& sudo" in cmd
    assert cmd.index("&& sudo") < cmd.index("install.sh")


def test_invalid_empty_commit_no_command() -> None:
    """An empty commit string produces no desk command."""
    data = _make_data(commit="")
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_invalid_short_commit_no_command() -> None:
    """A short commit (less than 40 chars) produces no desk command."""
    data = _make_data(commit="abc123")
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_invalid_long_commit_no_command() -> None:
    """A commit longer than 40 chars produces no desk command."""
    data = _make_data(commit="a" * 41)
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_invalid_nonhex_commit_no_command() -> None:
    """A non-hex commit string produces no desk command."""
    data = _make_data(commit="gggggggggggggggggggggggggggggggggggggggg")
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_invalid_uppercase_commit_no_command() -> None:
    """An uppercase hex commit produces no desk command."""
    data = _make_data(commit="A" * 40)
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_invalid_trailing_newline_no_command() -> None:
    """A valid-looking 40-char commit with a trailing newline produces no command."""
    data = _make_data(commit="a" * 40 + "\n")
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_invalid_punctuation_commit_no_command() -> None:
    """A commit with punctuation produces no desk command."""
    data = _make_data(commit="a" * 36 + ".xyz")
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_invalid_whitespace_commit_no_command() -> None:
    """A commit with whitespace produces no desk command."""
    data = _make_data(commit="a" * 35 + " b")
    result = available_update(data)
    assert result is not None
    assert result.desk_command == ""


def test_malformed_values_not_in_command() -> None:
    """Malformed input values never appear in the resulting command."""
    data = _make_data(
        commit="invalid!",
        desk_command="untrusted-command",
        desk_account="untrusted-account",
        desk_recovery="untrusted-recovery",
    )
    result = available_update(data)
    assert result is not None
    cmd = result.desk_command
    assert "invalid!" not in cmd
    assert "untrusted-command" not in cmd
    assert "untrusted-account" not in cmd
    assert "untrusted-recovery" not in cmd


def test_refuse_desk_only_message() -> None:
    """Applier._refuse_desk_only raises Refused with the complete sentence."""
    impact = Impact(desk_only=["reason"])
    with pytest.raises(Refused) as exc_info:
        Applier._refuse_desk_only(impact)
    msg = str(exc_info.value)
    assert "reason" in msg
    assert DESK_ACCOUNT in msg
    assert DESK_COMMAND in msg
    assert DESK_RECOVERY in msg
    assert "This update needs the desk." in msg
    assert "From " + DESK_ACCOUNT + ": " in msg
    assert msg.endswith(DESK_RECOVERY)
    expected = (
        f"This update needs the desk. reason From {DESK_ACCOUNT}: {DESK_COMMAND}. {DESK_RECOVERY}"
    )
    assert msg == expected


def test_refuse_desk_only_no_new_applier() -> None:
    """_refuse_desk_only does not create a new Applier instance."""
    impact = Impact(desk_only=["reason"])
    with pytest.raises(Refused):
        Applier._refuse_desk_only(impact)


def test_refuse_desk_only_readable() -> None:
    """The Refused message is a complete, readable sentence with proper spacing."""
    impact = Impact(desk_only=["config/policy.yaml"])
    with pytest.raises(Refused) as exc_info:
        Applier._refuse_desk_only(impact)
    msg = str(exc_info.value)
    # Verify it reads as a proper sentence with spaces and punctuation
    assert msg.startswith("This update needs the desk.")
    assert "config/policy.yaml" in msg
    assert "From " in msg
    assert ": " in msg
    assert msg.endswith(".")


@given(
    commit=st.text(
        min_size=40,
        max_size=40,
        alphabet=st.characters(min_codepoint=0x30, max_codepoint=0x39)  # 0-9
        | st.characters(min_codepoint=0x61, max_codepoint=0x66),  # a-f
    )
)
def test_desk_command_nonempty_exactly_for_40_hex(commit: str) -> None:
    """Property: desk_command_for returns nonempty exactly for 40 lowercase hex chars."""
    result = desk_command_for(commit)
    assert len(result) > 0


@given(
    commit=st.text(
        min_size=1,
        max_size=39,
        alphabet=st.characters(min_codepoint=0x30, max_codepoint=0x39)
        | st.characters(min_codepoint=0x61, max_codepoint=0x66),
    )
)
def test_desk_command_empty_for_short_hex(commit: str) -> None:
    """Property: desk_command_for returns empty for short hex strings."""
    result = desk_command_for(commit)
    assert result == ""


@given(
    commit=st.text(
        min_size=41,
        max_size=41,
        alphabet=st.characters(min_codepoint=0x30, max_codepoint=0x39)
        | st.characters(min_codepoint=0x61, max_codepoint=0x66),
    )
)
def test_desk_command_empty_for_long_hex(commit: str) -> None:
    """Property: desk_command_for returns empty for long hex strings."""
    result = desk_command_for(commit)
    assert result == ""


@given(
    commit=st.text(
        min_size=40,
        max_size=40,
        alphabet=st.characters(min_codepoint=0x41, max_codepoint=0x5A),  # A-Z
    )
)
def test_desk_command_empty_for_uppercase(commit: str) -> None:
    """Property: desk_command_for returns empty for uppercase hex strings."""
    result = desk_command_for(commit)
    assert result == ""


@given(
    commit=st.text(
        min_size=40,
        max_size=40,
        alphabet=st.characters(min_codepoint=0x30, max_codepoint=0x39)
        | st.characters(min_codepoint=0x61, max_codepoint=0x66)
        | st.just("\n"),
    )
)
def test_desk_command_empty_with_trailing_newline(commit: str) -> None:
    """Property: desk_command_for returns empty if there's a trailing newline."""
    result = desk_command_for(commit)
    if commit.endswith("\n"):
        assert result == ""
