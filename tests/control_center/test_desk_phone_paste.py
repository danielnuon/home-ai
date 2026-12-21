"""Tests for desk phone paste: multi-line commands survive newline flattening.

Regression for a phone terminal that pasted a multi-line shell command with all
newlines replaced by spaces, losing command boundaries.  Uses shlex.split and
plain string tests only.  Never runs shell text, subprocess, eval, Git or sudo.
"""

import shlex

from aiplatform.release.impact import DESK_COMMAND, desk_command_for


def _is_printable_ascii(text: str) -> bool:
    """Return True when every character is printable ASCII (0x20–0x7E)."""
    return all(0x20 <= ord(c) <= 0x7E for c in text)


def _flatten(command: str) -> str:
    """Simulate the phone-paste flattening: newlines → spaces, collapse runs."""
    return " ".join(command.split())


def _inner_steps(command: str) -> list[str]:
    """Split the inner quoted script at '; ' and return ordered steps."""
    tokens = shlex.split(command)
    inner = tokens[6]
    return inner.split("; ")


# ---------------------------------------------------------------------------
# Independent reference: an independently spelled list of expected steps
# ---------------------------------------------------------------------------

_EXPECTED_GENERIC_STEPS: tuple[str, ...] = (
    "cd /Users/owner/home-ai/repo",
    'test "$(git branch --show-current)" = main',
    "changes=$(git status --porcelain)",
    'test -z "$changes"',
    'test "$(git remote get-url origin)" = https://github.com/danielnuon/home-ai.git',
    "git fetch origin main",
    "target=$(git rev-parse FETCH_HEAD)",
    'git merge-base --is-ancestor "$target" FETCH_HEAD',
    'git merge --ff-only "$target"',
    'test "$(git rev-parse HEAD)" = "$target"',
    "git log -1 --oneline",
)

_EXPECTED_PINNED_STEPS: tuple[str, ...] = (
    "cd /Users/owner/home-ai/repo",
    'test "$(git branch --show-current)" = main',
    "changes=$(git status --porcelain)",
    'test -z "$changes"',
    'test "$(git remote get-url origin)" = https://github.com/danielnuon/home-ai.git',
    "git fetch origin main",
    "target=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    'git merge-base --is-ancestor "$target" FETCH_HEAD',
    'git merge --ff-only "$target"',
    'test "$(git rev-parse HEAD)" = "$target"',
    "git log -1 --oneline",
)

# ---------------------------------------------------------------------------
# Generic command tests
# ---------------------------------------------------------------------------


def test_desk_command_is_printable_ascii() -> None:
    """DESK_COMMAND contains only printable ASCII characters."""
    assert _is_printable_ascii(DESK_COMMAND)


def test_desk_command_survives_flattening() -> None:
    """Flattening newlines to spaces must not change any character."""
    assert _flatten(DESK_COMMAND) == DESK_COMMAND


def test_desk_command_shlex_tokens() -> None:
    """Outer shlex tokens: sudo -H -u owner /bin/sh -ec <script> && sudo install.sh."""
    tokens = shlex.split(DESK_COMMAND)
    assert tokens[:6] == ["sudo", "-H", "-u", "owner", "/bin/sh", "-ec"]
    assert tokens[7] == "&&"
    assert tokens[8] == "sudo"
    assert tokens[9] == "/Users/owner/home-ai/repo/scripts/install/install.sh"


def test_desk_command_inner_steps_count() -> None:
    """The inner script must have exactly 11 steps."""
    steps = _inner_steps(DESK_COMMAND)
    assert len(steps) == 11


def test_desk_command_inner_steps_match_reference() -> None:
    """Inner steps must match the independently spelled reference list."""
    steps = _inner_steps(DESK_COMMAND)
    assert steps == list(_EXPECTED_GENERIC_STEPS)


def test_desk_command_target_is_fetch_head() -> None:
    """Generic command uses $(git rev-parse FETCH_HEAD) for target."""
    steps = _inner_steps(DESK_COMMAND)
    assert steps[6] == "target=$(git rev-parse FETCH_HEAD)"


def test_desk_command_no_newlines() -> None:
    """The command must not contain any newline characters."""
    assert "\n" not in DESK_COMMAND


def test_desk_command_no_forced_reset() -> None:
    """The command must not suggest a hard reset, stash, git clean or force."""
    for forbidden in ("reset --hard", "stash", "git clean", "force"):
        assert forbidden not in DESK_COMMAND


# ---------------------------------------------------------------------------
# Pinned command tests (two distinct commits)
# ---------------------------------------------------------------------------


def test_pinned_command_is_printable_ascii() -> None:
    """A pinned desk command contains only printable ASCII characters."""
    pinned = desk_command_for("a" * 40)
    assert _is_printable_ascii(pinned)


def test_pinned_command_survives_flattening() -> None:
    """Flattening newlines to spaces must not change any character."""
    pinned = desk_command_for("a" * 40)
    assert _flatten(pinned) == pinned


def test_pinned_command_shlex_tokens() -> None:
    """Outer shlex tokens for pinned command match the generic structure."""
    pinned = desk_command_for("a" * 40)
    tokens = shlex.split(pinned)
    assert tokens[:6] == ["sudo", "-H", "-u", "owner", "/bin/sh", "-ec"]
    assert tokens[7] == "&&"
    assert tokens[8] == "sudo"
    assert tokens[9] == "/Users/owner/home-ai/repo/scripts/install/install.sh"


def test_pinned_command_inner_steps_count() -> None:
    """The pinned inner script must have exactly 11 steps."""
    pinned = desk_command_for("a" * 40)
    steps = _inner_steps(pinned)
    assert len(steps) == 11


def test_pinned_command_inner_steps_match_reference() -> None:
    """Pinned inner steps must match the independently spelled reference list."""
    pinned = desk_command_for("a" * 40)
    steps = _inner_steps(pinned)
    assert steps == list(_EXPECTED_PINNED_STEPS)


def test_pinned_command_target_is_literal_id() -> None:
    """Pinned command uses a literal 40-char hex id for target."""
    pinned = desk_command_for("a" * 40)
    steps = _inner_steps(pinned)
    assert steps[6] == "target=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def test_pinned_command_no_newlines() -> None:
    """The pinned command must not contain any newline characters."""
    pinned = desk_command_for("a" * 40)
    assert "\n" not in pinned


def test_pinned_command_no_forced_reset() -> None:
    """The pinned command must not suggest a hard reset, stash, git clean or force."""
    pinned = desk_command_for("a" * 40)
    for forbidden in ("reset --hard", "stash", "git clean", "force"):
        assert forbidden not in pinned


# ---------------------------------------------------------------------------
# Second distinct pinned commit
# ---------------------------------------------------------------------------


def test_second_pinned_command_is_printable_ascii() -> None:
    """A second distinct pinned desk command contains only printable ASCII."""
    pinned = desk_command_for("b" * 40)
    assert _is_printable_ascii(pinned)


def test_second_pinned_command_survives_flattening() -> None:
    """Flattening newlines to spaces must not change any character."""
    pinned = desk_command_for("b" * 40)
    assert _flatten(pinned) == pinned


def test_second_pinned_command_shlex_tokens() -> None:
    """Outer shlex tokens for second pinned command match the generic structure."""
    pinned = desk_command_for("b" * 40)
    tokens = shlex.split(pinned)
    assert tokens[:6] == ["sudo", "-H", "-u", "owner", "/bin/sh", "-ec"]
    assert tokens[7] == "&&"
    assert tokens[8] == "sudo"
    assert tokens[9] == "/Users/owner/home-ai/repo/scripts/install/install.sh"


def test_second_pinned_command_inner_steps_count() -> None:
    """The second pinned inner script must have exactly 11 steps."""
    pinned = desk_command_for("b" * 40)
    steps = _inner_steps(pinned)
    assert len(steps) == 11


def test_second_pinned_command_inner_steps_match_reference() -> None:
    """Second pinned inner steps must match the independently spelled reference."""
    pinned = desk_command_for("b" * 40)
    steps = _inner_steps(pinned)
    expected = tuple(
        s.replace("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "b" * 40)
        for s in _EXPECTED_PINNED_STEPS
    )
    assert steps == list(expected)


def test_second_pinned_command_target_is_literal_id() -> None:
    """Second pinned command uses a literal 40-char hex id for target."""
    pinned = desk_command_for("b" * 40)
    steps = _inner_steps(pinned)
    assert steps[6] == "target=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"


def test_second_pinned_command_no_newlines() -> None:
    """The second pinned command must not contain any newline characters."""
    pinned = desk_command_for("b" * 40)
    assert "\n" not in pinned


def test_second_pinned_command_no_forced_reset() -> None:
    """The second pinned command must not suggest a hard reset, stash, git clean or force."""
    pinned = desk_command_for("b" * 40)
    for forbidden in ("reset --hard", "stash", "git clean", "force"):
        assert forbidden not in pinned


# ---------------------------------------------------------------------------
# Invalid commit rejection
# ---------------------------------------------------------------------------


def test_invalid_commit_returns_empty_string() -> None:
    """desk_command_for returns '' for an invalid (non-40-char hex) commit."""
    assert desk_command_for("not-a-commit") == ""
    assert desk_command_for("abc") == ""
    assert desk_command_for("") == ""
