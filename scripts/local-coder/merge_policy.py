"""What the integrator may do with a finished factory item (spec v2 9.3.2, decision 259).

The integrator merges local work to ``main`` without Claude. These pure functions decide whether
it merges, waits for the Owner, holds or parks an item; whether the quality brake is on; and
which merges to revert when ``main`` goes red. The GitHub calls live elsewhere; nothing here
touches the network, files or the clock. Queue tasks mp1-mp3 write the bodies; the docstrings
and constants are the contract (pinned in ``test_factory_contracts.py``). This file is itself a
protected path.
"""

import dataclasses
from collections.abc import Sequence
from typing import NoReturn

RISKS = ("R0", "R1", "R2")
ACTIONS = ("merge", "wait_owner", "hold", "park")
BRAKE_WINDOW = 20
"""R1 merges looked back over for a revert or an escape."""
CLEAN_TO_REARM = 10
"""Owner-tapped clean R1 merges needed after the latest bad one to lift the brake."""
SEEDED_WINDOW = 30
"""Latest seeded-defect results the reviewer's catch rate is taken over."""
SEEDED_MIN_SAMPLES = 10
"""Fewer seeded results than this keeps the brake on: the reviewer is unmeasured."""
SEEDED_MIN_RATE = 0.70
DAILY_CAP = 10
"""Automatic merges per day."""


@dataclasses.dataclass(frozen=True)
class MergeRecord:
    """One merge the integrator made or the Owner approved, oldest first in any history.

    ``sha`` is the merge commit on ``main``; ``owner_tapped`` when the Owner approved it in
    Brain instead of an automatic merge; ``reverted`` when it was later reverted; ``escape``
    when a later fix's regression test traced a bug to it (9.3.2).
    """

    sha: str
    item: str
    risk: str
    owner_tapped: bool
    reverted: bool
    escape: bool


@dataclasses.dataclass(frozen=True)
class Decision:
    """What to do with one item, and a one-line reason for the Jobs page."""

    action: str
    reason: str


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes it."""
    raise NotImplementedError(f"Task {task} not yet written")


def brake(history: Sequence[MergeRecord], seeded: Sequence[bool]) -> tuple[bool, str]:
    """Whether R1 auto-merge is braked, and why.

    Checked in this order; the first that holds gives ``(True, reason)``:

    1. Fewer than :data:`SEEDED_MIN_SAMPLES` seeded results: ``"reviewer not yet measured"``.
    2. The share of ``True`` in the last :data:`SEEDED_WINDOW` seeded results is below
       :data:`SEEDED_MIN_RATE`: ``"reviewer caught <k> of <n> seeded defects"``.
    3. Among the last :data:`BRAKE_WINDOW` records whose ``risk`` is ``"R1"``, one is
       ``reverted`` or ``escape``, and fewer than :data:`CLEAN_TO_REARM` R1 records after the
       latest such record are ``owner_tapped`` and neither reverted nor an escape:
       ``"R1 <sha[:7]> was reverted"`` or ``"R1 <sha[:7]> let a bug through"`` (revert wins
       when both are set), naming the latest bad record.

    Otherwise ``(False, "")``. ``seeded`` is oldest first.

    Args:
        history: Merge records, oldest first.
        seeded: The reviewer's seeded-defect results (True = caught), oldest first.

    Returns:
        (braked, reason).
    """
    # 1. Fewer than SEEDED_MIN_SAMPLES seeded results
    if len(seeded) < SEEDED_MIN_SAMPLES:
        return (True, "reviewer not yet measured")

    # 2. The share of True in the last SEEDED_WINDOW seeded results is below SEEDED_MIN_RATE
    last_seeded = seeded[-SEEDED_WINDOW:]
    n = len(last_seeded)
    k = sum(1 for s in last_seeded if s)
    if k / n < SEEDED_MIN_RATE:
        return (True, f"reviewer caught {k} of {n} seeded defects")

    # 3. Among the last BRAKE_WINDOW R1 records, check for reverted or escape
    r1_records = [r for r in history if r.risk == "R1"]
    last_r1 = r1_records[-BRAKE_WINDOW:] if len(r1_records) > BRAKE_WINDOW else r1_records

    # Find the latest bad record (reverted or escape)
    latest_bad = None
    for r in last_r1:
        if r.reverted or r.escape:
            latest_bad = r

    if latest_bad is not None:
        # Check if revert wins when both are set
        if latest_bad.reverted:
            reason = f"R1 {latest_bad.sha[:7]} was reverted"
        else:
            reason = f"R1 {latest_bad.sha[:7]} let a bug through"

        # Count clean R1 records after the latest bad one
        bad_index = r1_records.index(latest_bad)
        after_bad = r1_records[bad_index + 1 :]
        clean_count = sum(
            1 for r in after_bad if r.owner_tapped and not r.reverted and not r.escape
        )
        if clean_count < CLEAN_TO_REARM:
            return (True, reason)

    return (False, "")


@dataclasses.dataclass(frozen=True)
class Item:
    """The facts :func:`decide` needs about one finished item.

    ``protected`` when the PR diff touches a protected path (checked against ``main``'s list);
    ``gates_passed`` when every local gate passed; ``ci_green`` when GitHub's required ``ci``
    check passed on the PR head.
    """

    risk: str
    protected: bool
    gates_passed: bool
    ci_green: bool


def decide(item: Item, braked: bool, merges_today: int, allow_r1: bool) -> Decision:
    """The integrator's action for one finished item.

    In this order: ``item.risk`` not in :data:`RISKS` raises; ``risk == "R2"`` or
    ``protected`` -> ``park`` ("protected path: needs an independent review"); not
    ``gates_passed`` -> ``hold`` ("local gates not passed"); not ``ci_green`` -> ``hold``
    ("waiting for ci"); ``risk == "R1"`` and (not ``allow_r1`` or ``braked``) -> ``wait_owner``
    ("R1 auto-merge is off" when not ``allow_r1``, else "quality brake is on");
    ``merges_today >= DAILY_CAP`` -> ``hold`` ("daily merge cap reached"); otherwise ``merge``
    ("all checks passed").

    Args:
        item: The item's facts.
        braked: From :func:`brake`.
        merges_today: Automatic merges already made today.
        allow_r1: The stage setting (False in F1, True from F2).

    Returns:
        The decision.

    Raises:
        ValueError: On an unknown risk class.
    """
    if item.risk not in RISKS:
        raise ValueError(f"Unknown risk: {item.risk!r}")
    if item.risk == "R2" or item.protected:
        return Decision(action="park", reason="protected path: needs an independent review")
    if not item.gates_passed or not item.ci_green:
        if not item.gates_passed:
            return Decision(action="hold", reason="local gates not passed")
        return Decision(action="hold", reason="waiting for ci")
    if item.risk == "R1" and (not allow_r1 or braked):
        reason = "R1 auto-merge is off" if not allow_r1 else "quality brake is on"
        return Decision(action="wait_owner", reason=reason)
    if merges_today >= DAILY_CAP:
        return Decision(action="hold", reason="daily merge cap reached")
    return Decision(action="merge", reason="all checks passed")


def revert_plan(since_green: Sequence[str], factory: set[str]) -> tuple[list[str], bool]:
    """Which merges to revert after ``main`` went red, newest first, and whether to alert.

    ``since_green`` is the merge shas on ``main`` after the last green commit, oldest first.
    When it is empty: ``([], True)`` (red with nothing to blame). When every sha is in
    ``factory``: those shas newest first and ``False``. Otherwise ``([], True)``: someone
    else's merge is involved, so the integrator alerts and pauses instead of reverting.

    Args:
        since_green: Merge shas since the last green commit, oldest first.
        factory: Shas the integrator merged.

    Returns:
        (shas to revert newest first, alert).
    """
    _ = (since_green, factory)
    _not_written("mp3-revert-plan")
