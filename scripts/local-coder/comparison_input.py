"""Audit-key mapping for the blind-arms comparison.

Provides a private function that shuffles twenty slice IDs into a
fixed-key mapping without exposing arm assignments to the auditor.
"""

from __future__ import annotations

import random
from collections.abc import Sequence

import comparison


def audit_keys(ids: Sequence[str], seed: int) -> dict[str, str]:
    """Return a private shuffled mapping of twenty slice IDs.

    Validates the IDs via ``comparison.assign_arms``, then shuffles a
    sorted copy with a separate seeded RNG so the auditor sees no arm
    ordering.

    Args:
        ids: Exactly twenty distinct, nonblank slice IDs.
        seed: Seed for the private random number generator. Must be an
            ``int`` but not a ``bool``.

    Returns:
        An insertion-ordered mapping from ``"case-01"`` through
        ``"case-20"`` to the shuffled original IDs.

    Raises:
        ValueError: If *ids* is not exactly twenty items, contains
            duplicates or blanks, or *seed* is not a plain integer.
    """
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    comparison.assign_arms(ids, seed)

    sorted_ids = sorted(ids)
    rng = random.Random("audit:" + str(seed))
    rng.shuffle(sorted_ids)

    return {f"case-{i + 1:02d}": sorted_ids[i] for i in range(20)}
