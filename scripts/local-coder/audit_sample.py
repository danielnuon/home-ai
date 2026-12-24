"""Select an independent audit sample from a stream of merged item ids.

Takes every fifth distinct id (ignoring duplicates and blanks) and filters
out ids that have already been sent, without shifting later picks.
"""

from collections.abc import Collection, Iterable


def audit_sample(merged: Iterable[str], already_sent: Collection[str]) -> list[str]:
    """Choose one unique automatically merged item in each group of five.

    Args:
        merged: The full chronological stream of automatically merged item ids.
        already_sent: Collection of ids that have already been sent (excluded).

    Returns:
        A list of selected ids, preserving input order.

    Raises:
        ValueError: If any id in *merged* is blank (empty or whitespace-only).
    """
    seen: set[str] = set()
    distinct: list[str] = []
    for item in merged:
        if not item or not item.strip():
            raise ValueError(f"Blank id in merged stream: {item!r}")
        if item not in seen:
            seen.add(item)
            distinct.append(item)

    selected: list[str] = []
    for i, item in enumerate(distinct, start=1):
        if i % 5 == 0 and item not in already_sent:
            selected.append(item)
    return selected


def feedback(rows: Iterable[tuple[str, str, str]]) -> dict[str, list[str]]:
    """Group audit findings by destination and collect blocking findings.

    Each row is a prevalidated tuple of (finding_id, severity, destination).
    Valid severities are 'blocking' and 'advisory'. Valid destinations are
    'lessons', 'edges', 'slop', and 'seeds'.

    Args:
        rows: Iterable of (finding_id, severity, destination) tuples.

    Returns:
        A dict with keys 'lessons', 'edges', 'slop', 'seeds', and 'blocking'.
        Each list contains unique finding ids in first-seen order.
        All blocking findings also appear in the 'blocking' list.

    Raises:
        ValueError: If any id is blank, the severity is invalid, the
            destination is invalid, or the same id has conflicting severity.
    """
    VALID_SEVERITIES = {"blocking", "advisory"}
    VALID_DESTINATIONS = {"lessons", "edges", "slop", "seeds"}

    result: dict[str, list[str]] = {
        "lessons": [],
        "edges": [],
        "slop": [],
        "seeds": [],
        "blocking": [],
    }
    seen_ids: dict[str, str] = {}  # id -> severity (first seen)

    for row in rows:
        finding_id, severity, destination = row

        if not finding_id or not finding_id.strip():
            raise ValueError(f"Blank id in feedback row: {finding_id!r}")

        if severity not in VALID_SEVERITIES:
            raise ValueError(f"Invalid severity {severity!r} for id {finding_id!r}")

        if destination not in VALID_DESTINATIONS:
            raise ValueError(f"Invalid destination {destination!r} for id {finding_id!r}")

        if finding_id in seen_ids:
            if seen_ids[finding_id] != severity:
                raise ValueError(
                    f"Conflicting severity for id {finding_id!r}: "
                    f"{seen_ids[finding_id]!r} vs {severity!r}"
                )
        else:
            seen_ids[finding_id] = severity

        if finding_id not in result[destination]:
            result[destination].append(finding_id)

        if severity == "blocking" and finding_id not in result["blocking"]:
            result["blocking"].append(finding_id)

    return result
