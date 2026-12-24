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
