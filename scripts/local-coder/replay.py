"""Summarize a candidate on a frozen public replay set.

Pure computation with no I/O. The caller supplies normalized public rows only,
never reads queues or logs.
"""

from __future__ import annotations

import math


def _validate_verdict(verdict: object) -> str:
    """Validate the verdict field.

    Args:
        verdict: The verdict value from a row.

    Returns:
        The validated verdict string.

    Raises:
        ValueError: If verdict is not one of the allowed values.
    """
    if verdict not in ("approved", "changes", "parked"):
        raise ValueError(f"Invalid verdict: {verdict!r}")
    return verdict


def _validate_merged(merged: object) -> bool:
    """Validate the merged field is exactly bool.

    Args:
        merged: The merged value from a row.

    Returns:
        The validated merged bool.

    Raises:
        ValueError: If merged is not a bool.
    """
    if not isinstance(merged, bool):
        raise ValueError(f"merged must be bool, got {type(merged).__name__}")
    return merged


def _validate_review_fixes(review_fixes: object) -> int:
    """Validate review_fixes is a non-negative int.

    Args:
        review_fixes: The review_fixes value from a row.

    Returns:
        The validated review_fixes int.

    Raises:
        ValueError: If review_fixes is not a non-negative int.
    """
    if isinstance(review_fixes, bool) or not isinstance(review_fixes, int):
        raise ValueError(
            f"review_fixes must be non-negative int, got {type(review_fixes).__name__}"
        )
    if review_fixes < 0:
        raise ValueError(f"review_fixes must be non-negative, got {review_fixes}")
    return review_fixes


def _validate_minutes(minutes: object) -> float:
    """Validate minutes is a finite non-negative number.

    Args:
        minutes: The minutes value from a row.

    Returns:
        The validated minutes as float.

    Raises:
        ValueError: If minutes is not a finite non-negative number.
    """
    if isinstance(minutes, bool):
        raise ValueError("minutes must be number, got bool")
    if not isinstance(minutes, (int, float)):
        raise ValueError(f"minutes must be number, got {type(minutes).__name__}")
    if minutes < 0:
        raise ValueError(f"minutes must be non-negative, got {minutes}")
    if not math.isfinite(minutes):
        raise ValueError(f"minutes must be finite, got {minutes}")
    return float(minutes)


def _validate_row(row: dict[str, object]) -> tuple[str, bool, int, float]:
    """Validate a single replay row and return its fields.

    Args:
        row: A dict with verdict, merged, review_fixes, minutes.

    Returns:
        Tuple of (verdict, merged, review_fixes, minutes).

    Raises:
        ValueError: If any field is missing or invalid.
    """
    for key in ("verdict", "merged", "review_fixes", "minutes"):
        if key not in row:
            raise ValueError(f"Missing field: {key}")

    return (
        _validate_verdict(row["verdict"]),
        _validate_merged(row["merged"]),
        _validate_review_fixes(row["review_fixes"]),
        _validate_minutes(row["minutes"]),
    )


def score(results: list[dict[str, object]]) -> dict[str, float]:
    """Score a list of normalized replay rows.

    Each row must contain:
        verdict: one of "approved", "changes", "parked"
        merged: bool
        review_fixes: non-negative int
        minutes: finite non-negative int or float

    Args:
        results: List of normalized public row dicts.

    Returns:
        A dict with keys ``accepted``, ``review_fixes``, and ``minutes``.
        ``accepted`` is the fraction of rows that are approved, merged,
        and have zero review fixes. ``review_fixes`` is the fraction of
        rows with at least one review fix. ``minutes`` is the total time.

    Raises:
        ValueError: If any row is missing a required field or has an
            invalid value (e.g. a bool where a number is expected).
    """
    if not results:
        return {"accepted": 0.0, "review_fixes": 0.0, "minutes": 0.0}

    total = len(results)
    accepted_count = 0
    fix_count = 0
    total_minutes: float = 0.0

    for row in results:
        verdict, merged, review_fixes, minutes = _validate_row(row)

        if verdict == "approved" and merged and review_fixes == 0:
            accepted_count += 1
        if review_fixes > 0:
            fix_count += 1
        total_minutes += minutes

    return {
        "accepted": accepted_count / total,
        "review_fixes": fix_count / total,
        "minutes": total_minutes,
    }
