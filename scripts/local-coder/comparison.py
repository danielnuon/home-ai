"""Arm assignment for the A/B blind-arms comparison.

The dispatcher splits exactly twenty slice IDs into two reproducible arms
(lean and lifecycle) using a seeded shuffle.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence

_METRICS = ("blocking", "fixes", "survived", "model_s", "wall_s")


def assign_arms(ids: Sequence[str], seed: int) -> dict[str, str]:
    """Assign twenty slice IDs to two reproducible arms.

    Args:
        ids: Exactly twenty distinct, nonblank slice IDs.
        seed: Seed for the private random number generator.

    Returns:
        A mapping from each ID to its arm label: ``"lean"`` for the first
        ten IDs after a seeded shuffle, ``"lifecycle"`` for the remaining ten.

    Raises:
        ValueError: If *ids* is not exactly twenty items, contains
            duplicates, or contains non-string or blank entries.
    """
    if isinstance(ids, (str, bytes)):
        raise ValueError("ids must be a sequence of strings")
    if not isinstance(ids, Sequence):
        raise ValueError("ids must be a sequence of strings")

    if len(ids) != 20:
        raise ValueError(f"expected exactly 20 IDs, got {len(ids)}")

    seen: set[str] = set()
    for item in ids:
        if not isinstance(item, str):
            raise ValueError(f"all IDs must be strings, got {type(item).__name__}")
        if not item.strip():
            raise ValueError("IDs must not be blank")
        if item in seen:
            raise ValueError(f"duplicate ID: {item!r}")
        seen.add(item)

    rng = random.Random(seed)
    shuffled = sorted(ids)
    rng.shuffle(shuffled)

    result: dict[str, str] = {}
    for i, sid in enumerate(shuffled):
        if i < 10:
            result[sid] = "lean"
        else:
            result[sid] = "lifecycle"

    return result


def compare(
    arms: Mapping[str, str],
    observations: Mapping[str, Mapping[str, int | float]],
) -> dict[str, object]:
    """Evaluate the blinded F2 comparison after audit.

    Sums the five metrics (blocking, fixes, survived, model_s, wall_s)
    per arm and decides whether to keep the lifecycle arm.

    Args:
        arms: Mapping from each of the 20 slice IDs to its arm label
            ("lean" or "lifecycle").
        observations: Mapping from each slice ID to a metric dict with
            keys blocking, fixes, survived, model_s, wall_s.

    Returns:
        A dict with keys "lean" and "lifecycle", each mapping the
        five metrics to their sums, plus "keep_lifecycle" which is
        "False" only when lifecycle blocking >= lean blocking AND
        lifecycle model_s > 2 * lean model_s.

    Raises:
        ValueError: If arms does not contain exactly 20 IDs with
            exactly 10 per arm, if observations has missing or extra
            IDs, if any metric dict is missing keys or has invalid
            values (bools, negatives, non-finite floats).
    """
    _validate_arms(arms)
    _validate_observations(arms, observations)
    sums = _compute_sums(arms, observations)
    keep_lifecycle = _decide_keep_lifecycle(sums)
    return {"lean": sums["lean"], "lifecycle": sums["lifecycle"], "keep_lifecycle": keep_lifecycle}


def _validate_arms(arms: Mapping[str, str]) -> None:
    """Validate the arms mapping."""
    if len(arms) != 20:
        raise ValueError(f"expected exactly 20 IDs in arms, got {len(arms)}")
    counts: dict[str, int] = {}
    for _sid, label in arms.items():
        if not isinstance(_sid, str):
            raise ValueError(f"all arm keys must be strings, got {type(_sid).__name__}")
        if not _sid.strip():
            raise ValueError("arm keys must not be blank")
        if label not in ("lean", "lifecycle"):
            raise ValueError(f"invalid arm label: {label!r}")
        counts[label] = counts.get(label, 0) + 1
    for label in ("lean", "lifecycle"):
        if counts.get(label, 0) != 10:
            raise ValueError(f"expected 10 {label} IDs, got {counts.get(label, 0)}")


def _validate_observations(
    arms: Mapping[str, str],
    observations: Mapping[str, Mapping[str, int | float]],
) -> None:
    """Validate the observations mapping."""
    if set(observations.keys()) != set(arms.keys()):
        raise ValueError("observations must have exactly the same IDs as arms")
    for sid, obs in observations.items():
        for key in _METRICS:
            if key not in obs:
                raise ValueError(f"missing metric {key!r} for {sid!r}")
            _validate_metric(key, obs[key], sid)


def _validate_metric(key: str, val: int | float, sid: str) -> None:
    """Validate a single metric value."""
    if isinstance(val, bool):
        raise ValueError(f"bool not allowed for {key} in {sid!r}")
    if key in ("blocking", "fixes", "survived"):
        if not isinstance(val, int) or val < 0:
            raise ValueError(f"{key} must be nonnegative int for {sid!r}")
    else:
        if not isinstance(val, (int, float)):
            raise ValueError(f"{key} must be finite nonnegative number for {sid!r}")
        if val < 0:
            raise ValueError(f"{key} must be nonnegative for {sid!r}")
        try:
            finite = math.isfinite(val)
        except OverflowError:
            raise ValueError(f"{key} must be finite for {sid!r}") from None
        if not finite:
            raise ValueError(f"{key} must be finite for {sid!r}")


def _compute_sums(
    arms: Mapping[str, str],
    observations: Mapping[str, Mapping[str, int | float]],
) -> dict[str, dict[str, int | float]]:
    """Compute per-arm metric sums."""
    sums: dict[str, dict[str, int | float]] = {
        "lean": {m: 0 for m in _METRICS},
        "lifecycle": {m: 0 for m in _METRICS},
    }
    for sid, obs in observations.items():
        arm = arms[sid]
        for m in _METRICS:
            sums[arm][m] += obs[m]
    for arm_name in sums:
        for m in _METRICS:
            if not math.isfinite(sums[arm_name][m]):
                raise ValueError(f"sum for {m!r} in {arm_name!r} is not finite")
    return sums


def _decide_keep_lifecycle(
    sums: dict[str, dict[str, int | float]],
) -> bool:
    """Decide whether to keep the lifecycle arm."""
    lean_blocking = sums["lean"]["blocking"]
    lifecycle_blocking = sums["lifecycle"]["blocking"]
    lean_model_s = sums["lean"]["model_s"]
    lifecycle_model_s = sums["lifecycle"]["model_s"]
    return not (lifecycle_blocking >= lean_blocking and lifecycle_model_s > 2 * lean_model_s)
