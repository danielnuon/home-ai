"""The compact Brain image queue and result views.

MediaItem represents a prefiltered image job with only the fields needed
for the queue and results display.  MediaOverview groups items into active
(queued or running) and history (everything else).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from control_center.contract.base import ContractModel


class MediaItem(ContractModel):
    """A single prefiltered image job for the queue and results views."""

    id: str
    status: Literal["queued", "running", "done", "failed", "cancelled"]
    width: int
    height: int
    created: str
    started: str | None
    finished: str | None


class MediaOverview(ContractModel):
    """Active and history image items."""

    active: list[MediaItem]
    history: list[MediaItem]


def image_overview(items: Iterable[MediaItem]) -> MediaOverview:
    """Split newest-first items into active and history groups.

    Active items are those with status ``queued`` or ``running``.
    Everything else goes into history.  Relative order within each group
    is preserved.

    Raises ``ValueError`` on duplicate ids, empty/whitespace ids, or
    dimensions below one.
    """
    seen: set[str] = set()
    active: list[MediaItem] = []
    history: list[MediaItem] = []

    for item in items:
        item_id = item.id
        if not item_id or item_id.isspace():
            raise ValueError("empty or whitespace-only id")
        if item_id in seen:
            raise ValueError(f"duplicate id: {item_id}")
        seen.add(item_id)
        if item.width < 1 or item.height < 1:
            raise ValueError(f"dimensions below one: {item.width}x{item.height}")
        if item.status in ("queued", "running"):
            active.append(item)
        else:
            history.append(item)

    return MediaOverview(active=active, history=history)
