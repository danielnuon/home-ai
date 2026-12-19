"""Arm assignment for the A/B blind-arms comparison.

The dispatcher splits exactly twenty slice IDs into two reproducible arms
(lean and lifecycle) using a seeded shuffle.
"""

from __future__ import annotations

import random
from collections.abc import Sequence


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
    if not isinstance(ids, (list, tuple)):
        raise ValueError("ids must be a sequence of strings")

    if len(ids) != 20:
        raise ValueError(f"expected exactly 20 IDs, got {len(ids)}")

    seen: set[str] = set()
    for item in ids:
        if not isinstance(item, str):
            raise ValueError(f"all IDs must be strings, got {type(item).__name__}")
        if item == "":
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
