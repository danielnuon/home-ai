"""Build brief items from open Atlas suggestions.

Provides a frozen dataclass for suggestion records and a pure function that
converts them into display-only brief items.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from aiplatform.personal.brief import Item


@dataclass(frozen=True)
class BriefSuggestion:
    """One suggestion record from the suggestion store.

    Attributes:
        id: Unique identifier for the suggestion.
        title: Screened title ready for plain display.
        state: Current lifecycle state of the suggestion.
    """

    id: str
    title: str
    state: str


def suggestion_items(
    rows: Iterable[BriefSuggestion],
    *,
    away: bool,
) -> tuple[Item, ...]:
    """Build brief items from open Atlas suggestions.

    Args:
        rows: Iterable of BriefSuggestion records in newest-first order.
        away: When True, the owner is away and no items should be returned.

    Returns:
        A tuple of Item instances, one per eligible open suggestion,
        limited to six items in original order.

    Raises:
        ValueError: If a row has a blank id or a blank trimmed title.
    """
    if away:
        return ()

    seen: set[str] = set()
    results: list[Item] = []

    for row in rows:
        rid = row.id
        if not rid:
            raise ValueError("suggestion id must not be blank")

        if rid in seen:
            continue
        seen.add(rid)

        if row.state != "open":
            continue

        trimmed = row.title.strip()
        if not trimmed:
            raise ValueError(f"suggestion title must not be blank for id={rid}")

        results.append(
            Item(
                title=f"Atlas suggests: {trimmed}",
                when=None,
                ref=rid,
                domain="atlas",
            )
        )

        if len(results) >= 6:
            break

    return tuple(results)
