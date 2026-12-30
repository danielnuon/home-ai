"""Test the exact revert scope after a sequence of factory merges.

Exercises main_watch.response with synthetic real parent chains in
newest-first order using 40-lowercase-hex SHAs.  No external calls,
no real queue, no model, no keychain, no external API.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import main_watch
import merge_policy

# ---------------------------------------------------------------------------
# Helpers – deterministic fake SHAs with real parent chains
# ---------------------------------------------------------------------------


def _sha(n: int) -> str:
    """Return a deterministic 40-hex SHA from *n*."""
    return format(n, "040x")


def _chain(n: int) -> list[tuple[str, str, str]]:
    """Build a newest-first chain: sha(n) … sha(1), root at sha(0).

    Each sha(i) has parent sha(i-1); sha(0) has empty parent (root).
    """
    rows: list[tuple[str, str, str]] = []
    for i in range(n, 0, -1):
        parent = _sha(i - 1) if i > 1 else ""
        rows.append((_sha(i), parent, ""))
    return rows


def _with_state(chain: list[tuple[str, str, str]], states: list[str]) -> list[tuple[str, str, str]]:
    """Attach CI states to the first *len(states)* rows of *chain*."""
    result = list(chain)
    for i, state in enumerate(states):
        result[i] = (result[i][0], result[i][1], state)
    return result


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_green_head_returns_healthy() -> None:
    """A green head returns ('healthy', ())."""
    chain = _with_state(_chain(3), ["green", "red", "red"])
    head = _sha(3)
    factory = {_sha(1), _sha(2), _sha(3)}
    result = main_watch.response(iter(chain), head, factory)
    assert result == ("healthy", ())


def test_no_green_baseline_returns_pause() -> None:
    """No green commit at all → window is None → pause."""
    chain = _with_state(_chain(3), ["red", "red", "red"])
    head = _sha(3)
    factory = {_sha(1), _sha(2), _sha(3)}
    result = main_watch.response(iter(chain), head, factory)
    assert result == ("pause", ())


def test_pending_in_window_returns_pause() -> None:
    """A pending check before the nearest green blocks rollback."""
    chain = _with_state(_chain(4), ["pending", "red", "red", "green"])
    head = _sha(4)
    factory = {_sha(1), _sha(2), _sha(3), _sha(4)}
    result = main_watch.response(iter(chain), head, factory)
    assert result == ("pause", ())


def test_wrong_current_head_returns_pause() -> None:
    """Head SHA does not match the first row → pause."""
    chain = _with_state(_chain(3), ["green", "red", "red"])
    wrong_head = _sha(99)
    factory = {_sha(1), _sha(2), _sha(3)}
    result = main_watch.response(iter(chain), wrong_head, factory)
    assert result == ("pause", ())


def test_two_failed_factory_commits_propose_newest_first() -> None:
    """Two failed factory commits followed by a success propose both
    in newest-first order.
    """
    chain = _with_state(_chain(5), ["red", "red", "green", "red", "red"])
    head = _sha(5)
    factory = {_sha(1), _sha(2), _sha(3), _sha(4), _sha(5)}
    result = main_watch.response(iter(chain), head, factory)
    assert result[0] == "propose"
    assert result[1] == (_sha(5), _sha(4))


def test_nonfactory_commit_among_reds_prevents_auto_rollback() -> None:
    """When a non-factory commit is in the red window, revert_plan
    returns alert=True → response is ('pause', ()).
    """
    chain = _with_state(_chain(5), ["red", "red", "green", "red", "red"])
    head = _sha(5)
    # _sha(5) is NOT in the factory set
    factory = {_sha(1), _sha(2), _sha(3), _sha(4)}
    result = main_watch.response(iter(chain), head, factory)
    assert result == ("pause", ())


def test_factory_set_unchanged() -> None:
    """response() must never mutate the factory set."""
    chain = _with_state(_chain(3), ["green", "red", "red"])
    head = _sha(3)
    factory = {_sha(1), _sha(2), _sha(3)}
    original = set(factory)
    main_watch.response(iter(chain), head, factory)
    assert factory == original


def test_empty_history_returns_pause() -> None:
    """Empty history → since_last_green returns None → pause."""
    factory: set[str] = set()
    result = main_watch.response(iter([]), _sha(1), factory)
    assert result == ("pause", ())


def test_single_green_head_returns_healthy() -> None:
    """A single green commit at the head returns healthy."""
    chain = _with_state(_chain(1), ["green"])
    head = _sha(1)
    factory = {_sha(1)}
    result = main_watch.response(iter(chain), head, factory)
    assert result == ("healthy", ())


def test_three_failed_factory_commits_propose_all_newest_first() -> None:
    """Three consecutive factory failures propose all three newest first."""
    chain = _with_state(_chain(6), ["red", "red", "red", "green", "red", "red"])
    head = _sha(6)
    factory = {_sha(i) for i in range(1, 7)}
    result = main_watch.response(iter(chain), head, factory)
    assert result[0] == "propose"
    assert result[1] == (_sha(6), _sha(5), _sha(4))


def test_mixed_factory_and_nonfactory_prevents_propose() -> None:
    """A mix of factory and non-factory red commits → alert → pause."""
    chain = _with_state(_chain(4), ["red", "red", "green", "red"])
    head = _sha(4)
    factory = {_sha(4), _sha(2)}  # sha1 is not in factory
    result = main_watch.response(iter(chain), head, factory)
    assert result == ("pause", ())


def test_valid_ci_state_names() -> None:
    """Only 'green', 'red', 'pending' are valid states."""
    assert "green" in main_watch._VALID_STATES
    assert "red" in main_watch._VALID_STATES
    assert "pending" in main_watch._VALID_STATES


def test_revert_plan_empty_returns_alert() -> None:
    """Empty since_green → alert=True."""
    shas, alert = merge_policy.revert_plan([], set())
    assert shas == []
    assert alert is True


def test_revert_plan_all_factory_returns_reversed() -> None:
    """All factory commits → returned newest first, no alert."""
    since_green = [_sha(1), _sha(2), _sha(3)]
    factory = set(since_green)
    shas, alert = merge_policy.revert_plan(since_green, factory)
    assert shas == [_sha(3), _sha(2), _sha(1)]
    assert alert is False


def test_revert_plan_mixed_returns_alert() -> None:
    """Non-factory commit in since_green → alert=True."""
    since_green = [_sha(1), _sha(2), _sha(3)]
    factory = {_sha(1), _sha(3)}  # sha2 is not in factory
    shas, alert = merge_policy.revert_plan(since_green, factory)
    assert shas == []
    assert alert is True
