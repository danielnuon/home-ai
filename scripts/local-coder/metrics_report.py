"""Aggregate job metrics from queue attempt rows.

Pure Phase 3 input over decoded metrics.jsonl rows; no file access.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping


def attempt_totals(
    rows: Iterable[Mapping[str, object]],
) -> dict[str, int | float]:
    """Compute aggregate job metrics from attempt rows.

    Consumes *rows* once. For each row, extracts ``result`` and ``wall_s``.
    A valid result is one of ``"review"``, ``"infra"``, or ``"failed"``.
    ``wall_s`` must be a finite, non-negative number (not a boolean).
    Rows with missing, null, or invalid fields increment ``skipped`` only.

    Args:
        rows: Iterable of decoded metrics.jsonl row mappings.

    Returns:
        A dict with keys ``attempts``, ``review``, ``failed``, ``infra``,
        ``skipped``, and ``wall_s`` (sum of valid wall_s values).

    Raises:
        ValueError: If *rows* is not iterable.
    """
    attempts: int = 0
    review: int = 0
    failed: int = 0
    infra: int = 0
    skipped: int = 0
    wall_s: float = 0.0

    for row in rows:
        attempts += 1
        result = row.get("result")
        wall_s_val = row.get("wall_s")

        # Validate wall_s: must be a number (not bool), finite, non-negative
        valid_wall = (
            wall_s_val is not None
            and not isinstance(wall_s_val, bool)
            and isinstance(wall_s_val, (int, float))
            and math.isfinite(wall_s_val)
            and wall_s_val >= 0
        )

        # Validate result
        if isinstance(result, str) and result in ("review", "infra", "failed"):
            if result == "review":
                review += 1
            elif result == "infra":
                infra += 1
            else:
                failed += 1
            if valid_wall:
                wall_s += float(wall_s_val)  # type: ignore[arg-type]
        else:
            skipped += 1

    return {
        "attempts": attempts,
        "review": review,
        "failed": failed,
        "infra": infra,
        "skipped": skipped,
        "wall_s": wall_s,
    }
