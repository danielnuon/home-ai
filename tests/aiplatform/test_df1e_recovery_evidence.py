"""Offline tests for the recovery-plan factory.

Verifies that recovery_plan calls main_watch.response and correctly
translates its action into a ``(action, items)`` pair.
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

# History is newest-first: (SHA_C, SHA_B, "red"), (SHA_B, SHA_A, "red"), (SHA_A, "", "green")
RED_TWO = [
    (SHA_C, SHA_B, "red"),
    (SHA_B, SHA_A, "red"),
    (SHA_A, "", "green"),
]

HEAD_GREEN = [
    (SHA_C, SHA_B, "green"),
]

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_healthy_head() -> None:
    """A green head returns healthy with empty items."""
    result = recovery_plan.recovery_plan(
        HEAD_GREEN,
        SHA_C,
        [],
    )
    assert result == ("healthy", ())


def test_red_chain_all_factory_propose() -> None:
    """All merges in factory: propose with items in response order."""
    merges = [
        _rec(SHA_A, "item-a"),
        _rec(SHA_B, "item-b"),
        _rec(SHA_C, "item-c"),
    ]
    result = recovery_plan.recovery_plan(
        RED_TWO,
        SHA_C,
        merges,
    )
    assert result[0] == "propose"
    assert len(result[1]) == 2
    # response returns newest first, so SHA_C then SHA_B
    assert result[1][0] == (SHA_C, "item-c")
    assert result[1][1] == (SHA_B, "item-b")


def test_mixed_ownership_pause() -> None:
    """A merge not in factory causes pause."""
    # SHA_C's merge is reverted so it's excluded from unreverted set
    merges = [
        _rec(SHA_A, "item-a"),
        _rec(SHA_B, "item-b"),
        _rec(SHA_C, "item-c", reverted=True),
    ]
    result = recovery_plan.recovery_plan(
        RED_TWO,
        SHA_C,
        merges,
    )
    assert result == ("pause", ())


def test_previously_reverted_merge_excluded() -> None:
    """A previously reverted merge is excluded from unreverted set."""
    merges = [
        _rec(SHA_A, "item-a", reverted=True),
        _rec(SHA_B, "item-b", reverted=True),
        _rec(SHA_C, "item-c"),
    ]
    # Only SHA_C is unreverted; since_green returns (SHA_B, SHA_C)
    # but SHA_B is not in unreverted, so revert_plan alerts -> pause
    result = recovery_plan.recovery_plan(
        RED_TWO,
        SHA_C,
        merges,
    )
    assert result == ("pause", ())


def test_pending_ci_pause() -> None:
    """A pending CI state in the window causes pause."""
    history = [
        (SHA_C, SHA_B, "red"),
        (SHA_B, SHA_A, "pending"),
        (SHA_A, "", "green"),
    ]
    merges = [
        _rec(SHA_A, "item-a"),
        _rec(SHA_B, "item-b"),
        _rec(SHA_C, "item-c"),
    ]
    result = recovery_plan.recovery_plan(
        history,
        SHA_C,
        merges,
    )
    assert result == ("pause", ())


def test_duplicate_sha_rejected() -> None:
    """Duplicate commit SHAs raise ValueError."""
    merges = [
        _rec(SHA_A, "item-a"),
        _rec(SHA_A, "item-dup"),
    ]
    with pytest.raises(ValueError, match="duplicate commit SHA"):
        recovery_plan.recovery_plan(RED_TWO, SHA_C, merges)


def test_duplicate_item_rejected() -> None:
    """Duplicate item ids raise ValueError."""
    merges = [
        _rec(SHA_A, "item-x"),
        _rec(SHA_B, "item-x"),
    ]
    with pytest.raises(ValueError, match="duplicate item id"):
        recovery_plan.recovery_plan(RED_TWO, SHA_C, merges)


def test_blank_item_rejected() -> None:
    """A blank item id raises ValueError."""
    merges = [
        _rec(SHA_A, ""),
    ]
    with pytest.raises(ValueError, match="blank item id"):
        recovery_plan.recovery_plan(RED_TWO, SHA_C, merges)


def test_non_boolean_reverted_rejected() -> None:
    """A non-boolean reverted flag raises ValueError."""
    bad_rec = MergeRecord(
        sha=SHA_A,
        item="item-a",
        risk="low",
        owner_tapped=False,
        reverted=1,  # type: ignore[arg-type]
        escape=False,
    )
    with pytest.raises(ValueError, match="non-boolean reverted flag"):
        recovery_plan.recovery_plan(RED_TWO, SHA_C, [bad_rec])


def test_generators_as_input() -> None:
    """Both history and merges can be generators."""
    history_gen = iter(
        [
            (SHA_C, SHA_B, "red"),
            (SHA_B, SHA_A, "red"),
            (SHA_A, "", "green"),
        ]
    )
    merges_gen = iter(
        [
            _rec(SHA_A, "item-a"),
            _rec(SHA_B, "item-b"),
            _rec(SHA_C, "item-c"),
        ]
    )
    result = recovery_plan.recovery_plan(
        history_gen,
        SHA_C,
        merges_gen,
    )
    assert result[0] == "propose"
    assert len(result[1]) == 2
    assert result[1][0] == (SHA_C, "item-c")
    assert result[1][1] == (SHA_B, "item-b")


def test_no_mutation_of_history() -> None:
    """The input history list is never mutated."""
    history = [
        (SHA_C, SHA_B, "red"),
        (SHA_B, SHA_A, "red"),
        (SHA_A, "", "green"),
    ]
    original = list(history)
    recovery_plan.recovery_plan(history, SHA_C, [])
    assert history == original


def test_no_mutation_of_merges() -> None:
    """The input merges list is never mutated."""
    merges = [
        _rec(SHA_A, "item-a"),
        _rec(SHA_B, "item-b"),
        _rec(SHA_C, "item-c"),
    ]
    original = list(merges)
    recovery_plan.recovery_plan(RED_TWO, SHA_C, merges)
    assert merges == original
