"""Select factory merges touched by a regression within the trace window.

Given already-verified full blamed SHAs and factory merge timestamps, return each
candidate merge once in first-touched order if its age relative to the fix is
between 0 and 30 days inclusive (UTC comparison).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from merge_policy import MergeRecord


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


def mark_escapes(
    history: Sequence[MergeRecord],
    probes: Mapping[str, tuple[int, int]],
) -> list[MergeRecord]:
    """Mark records whose SHA matches a confirmed escape probe.

    A probe is a (old_exit_code, fixed_exit_code) pair. Only the exact
    ``(1, 0)`` pair establishes an escape.  Matching records get
    ``escape=True`` via :func:`dataclasses.replace`; all other fields are
    preserved.  Unknown probes and collection errors have no effect.

    Args:
        history: Merge records, oldest first.
        probes: Mapping of SHA to (old pytest exit code, fixed pytest exit code).

    Returns:
        New list of MergeRecord instances with ``escape`` set where matched.

    Raises:
        TypeError: If a probe value is not a 2-tuple of exact ints.
    """
    result: list[MergeRecord] = []
    for record in history:
        probe = probes.get(record.sha)
        if probe is not None:
            old_code, new_code = probe
            if (
                isinstance(old_code, int)
                and not isinstance(old_code, bool)
                and isinstance(new_code, int)
                and not isinstance(new_code, bool)
                and old_code == 1
                and new_code == 0
            ):
                record = replace(record, escape=True)
        result.append(record)
    return result
