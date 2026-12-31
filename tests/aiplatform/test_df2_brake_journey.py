"""Test the R1 safety brake across a full recovery journey."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts" / "local-coder"))

from merge_policy import Item, MergeRecord, brake, decide


def _sha(i: int) -> str:
    return f"sha{i:04x}"


def _mr(sha, risk, owner_tapped=False, reverted=False, escape=False):
    return MergeRecord(
        sha=sha,
        item=f"item-{sha}",
        risk=risk,
        owner_tapped=owner_tapped,
        reverted=reverted,
        escape=escape,
    )


def _check(item, braked, expected_action, expected_substring):
    d = decide(item, braked, 0, True)
    assert d.action == expected_action
    assert expected_substring in d.reason


def test_brake_full_recovery_journey():
    """Exercise brake and decide together through a recovery journey."""
    item_r1 = Item(risk="R1", protected=False, gates_passed=True, ci_green=True)
    seeded_21 = [True] * 21 + [False] * 9  # 21/30 caught
    history = [_mr(_sha(i), "R0") for i in range(20)]

    # 21/30 caught passes the rate check
    braked, reason = brake(history, seeded_21)
    assert not braked
    assert reason == ""
    assert decide(item_r1, braked, 0, True).action == "merge"

    # 20/30 caught fails the rate check
    braked, reason = brake(history, [True] * 20 + [False] * 10)
    assert braked
    assert "caught 20 of 30" in reason
    _check(item_r1, braked, "wait_owner", "quality brake is on")

    # Too few samples holds for owner
    braked, reason = brake(history, [True] * 7 + [False] * 2)
    assert braked
    assert "not yet measured" in reason
    _check(item_r1, braked, "wait_owner", "quality brake is on")

    # Add an R1 revert
    history.append(_mr(_sha(20), "R1", reverted=True))
    braked, reason = brake(history, seeded_21)
    assert braked
    assert "was reverted" in reason
    _check(item_r1, braked, "wait_owner", "quality brake is on")

    # Nine clean Owner taps with interleaved R0 rows: R1 still waits
    for i in range(9):
        history.append(_mr(_sha(21 + 2 * i), "R1", owner_tapped=True))
        history.append(_mr(_sha(22 + 2 * i), "R0"))
    braked, reason = brake(history, seeded_21)
    assert braked
    _check(item_r1, braked, "wait_owner", "quality brake is on")

    # Tenth clean Owner tap restores eligibility with sufficient seeds
    history.append(_mr(_sha(39), "R1", owner_tapped=True))
    braked, reason = brake(history, seeded_21)
    assert not braked
    assert reason == ""
    assert decide(item_r1, braked, 0, True).action == "merge"

    # Another escape resets the count
    history.append(_mr(_sha(40), "R1", escape=True))
    braked, reason = brake(history, seeded_21)
    assert braked
    assert "let a bug through" in reason
    _check(item_r1, braked, "wait_owner", "quality brake is on")

    # Ten untapped merges cannot clear it
    for i in range(10):
        history.append(_mr(_sha(41 + i), "R1", owner_tapped=False))
    braked, reason = brake(history, seeded_21)
    assert braked
    _check(item_r1, braked, "wait_owner", "quality brake is on")

    # R2 still parks
    item_r2 = Item(risk="R2", protected=False, gates_passed=True, ci_green=True)
    assert decide(item_r2, True, 0, True).action == "park"

    # Protected R0 still parks
    item_prot = Item(risk="R0", protected=True, gates_passed=True, ci_green=True)
    assert decide(item_prot, False, 0, True).action == "park"

    # Explicit R1 switch off waits for Owner even after recovery
    d = decide(item_r1, False, 0, False)
    assert d.action == "wait_owner"
    assert "R1 auto-merge is off" in d.reason
