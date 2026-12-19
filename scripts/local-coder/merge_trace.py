"""Select factory merges touched by a regression within the trace window.

Given already-verified full blamed SHAs and factory merge timestamps, return each
candidate merge once in first-touched order if its age relative to the fix is
between 0 and 30 days inclusive (UTC comparison).
"""

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta


def candidates(
    blamed: Iterable[str],
    merges: Mapping[str, datetime],
    fixed_at: datetime,
) -> list[str]:
    """Return factory-merge SHAs that are escape candidates.

    A merge is a candidate when its timestamp is within 30 days of the fix
    (inclusive on both ends) and the merge is not in the future relative to
    the fix.  Unknown SHAs, short-prefix-only hits, and future merges are
    silently skipped.

    Args:
        blamed: Full blamed SHAs in first-touched order.
        merges: Factory merge timestamps keyed by exact SHA.
        fixed_at: The fix commit timestamp (must be timezone-aware).

    Returns:
        Candidate SHAs in blamed order, each appearing at most once.

    Raises:
        ValueError: If *fixed_at* is naive or a matched merge timestamp is naive.
    """
    if fixed_at.tzinfo is None:
        raise ValueError("fixed_at must be timezone-aware")

    fixed_utc = fixed_at.astimezone(UTC)
    window_start = fixed_utc - timedelta(days=30)

    seen: set[str] = set()
    result: list[str] = []

    for sha in blamed:
        if sha in seen:
            continue
        if sha not in merges:
            continue

        merge_time = merges[sha]
        if merge_time.tzinfo is None:
            raise ValueError(f"merge timestamp for {sha} must be timezone-aware")

        merge_utc = merge_time.astimezone(UTC)

        # Skip future merges (merge after fix)
        if merge_utc > fixed_utc:
            continue

        # Skip merges older than 30 days
        if merge_utc < window_start:
            continue

        seen.add(sha)
        result.append(sha)

    return result
