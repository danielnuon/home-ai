"""Truth-table tests for recovery_step.next_action across all 48 fact combos."""

import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_SCRIPT))
from recovery_step import next_action  # noqa: E402

_FIXED_MERGED = "a" * 40
_HEADS = [True, False]
_TREES = [True, False]
_STATES = ["missing", "open", "closed", "merged"]
_CHECKS = ["pending", "failure", "success"]


def _expected(head: bool, tree: bool, state: str, check: str) -> str:
    """Return the expected next_action for given facts."""
    if not tree:
        return "park"
    if state == "merged":
        return "record"
    if not head:
        return "refresh"
    if state == "open":
        return {"pending": "wait", "failure": "park", "success": "ready"}[check]
    if state == "missing":
        return "propose"
    return "park"


@pytest.mark.parametrize("head", _HEADS)
@pytest.mark.parametrize("tree", _TREES)
@pytest.mark.parametrize("state", _STATES)
@pytest.mark.parametrize("check", _CHECKS)
def test_all_48_combinations(head: bool, tree: bool, state: str, check: str) -> None:
    """Verify next_action for every combination of verified rollback facts."""
    merged = _FIXED_MERGED if state == "merged" else None
    result = next_action(
        head_matches=head, tree_matches=tree, pr_state=state, check=check, merged_sha=merged
    )
    expected = _expected(head, tree, state, check)
    assert result == expected, (
        f"head={head}, tree={tree}, state={state}, check={check}: "
        f"expected {expected!r}, got {result!r}"
    )
