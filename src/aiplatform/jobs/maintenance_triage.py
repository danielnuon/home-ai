"""Prioritize unresolved findings for weekly reviewer triage."""

from __future__ import annotations

from collections.abc import Iterable

from aiplatform.maintenance.findings import Finding


def weekly_findings(findings: Iterable[Finding], limit: int) -> tuple[str, ...]:
    """Return at most *limit* finding ids for weekly triage.

    Select only open or unconfirmed findings, sort by highest priority,
    then earliest first_seen ISO timestamp, then id ascending.  Drop
    repeated fingerprints keeping the first in that order.

    Args:
        findings: Iterable of Finding objects already class-filtered
            for one repo.
        limit: Maximum number of finding ids to return.  Must be
            non-negative.

    Returns:
        A tuple of at most *limit* finding ids, ordered by priority
        (descending), first_seen (ascending), and id (ascending).

    Raises:
        ValueError: If *limit* is negative.
    """
    if limit < 0:
        raise ValueError("limit must be non-negative")

    if limit == 0:
        return ()

    # Filter to open or unconfirmed
    eligible: list[Finding] = [f for f in findings if f.status in ("open", "unconfirmed")]

    # Sort: highest priority first, earliest first_seen, then id ascending
    eligible.sort(key=lambda f: (-f.priority, f.first_seen, f.id))

    # Deduplicate by fingerprint, keeping first occurrence
    seen: set[str] = set()
    result: list[str] = []
    for f in eligible:
        if f.fingerprint not in seen:
            seen.add(f.fingerprint)
            result.append(f.id)
        if len(result) >= limit:
            break

    return tuple(result)
