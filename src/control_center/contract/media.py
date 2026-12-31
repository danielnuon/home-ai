"""The Media page: pictures made on this Mac, their queue and their results.

`MediaPage` is what the page shows and `PictureRequest` what it sends (spec v2 5.1). A picture's
prompt is shown to the Owner here and nowhere else: the model worker's own job list leaves it out.

MediaItem represents a prefiltered image job with only the fields needed
for the queue and results display.  MediaOverview groups items into active
(queued or running) and history (everything else).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from pydantic import Field

from control_center.contract.base import ContractModel

PROMPT_MAX = 1000
"""Longest description of a picture; the same as `image_jobs.MAX_PROMPT`."""
PICTURES_SHOWN = 200
"""How many finished pictures the page holds, newest first."""
DELETED_DAYS = 30
"""How long a deleted picture can be put back."""
Shape = Literal["square", "wide", "tall"]
SHAPES: dict[Shape, tuple[int, int]] = {
    "square": (1024, 1024),
    "wide": (1024, 768),
    "tall": (768, 1024),
}
"""Width and height in pixels for each shape, all sides the image queue accepts."""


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


class PictureRequest(ContractModel):
    """What the Owner asks for on the Media page."""

    prompt: str = Field(min_length=1, max_length=PROMPT_MAX)
    shape: Shape


class Picture(MediaItem):
    """One picture, from waiting in the queue to finished or deleted.

    `seed` repeats a picture with the same words; `seconds` is how long it took. `error` is a short
    plain sentence for a failed one. `deleted` is when it was deleted, and it goes for good
    `DELETED_DAYS` later.
    """

    prompt: str
    seed: int | None
    asked_by: str
    seconds: float | None
    error: str
    deleted: str | None


class MediaPage(ContractModel):
    """The Media page: the queue, the finished pictures and the numbers above them.

    `available` is false when the image service doesn't answer, with `problem` in plain words.
    `queue` holds running and waiting pictures, the one that goes first at the top, and `failed`
    those of the last seven days. `waiting_for` says why a waiting picture hasn't started, or is
    empty. `seconds_left` is an estimate from recent pictures, None before the first one.
    """

    available: bool
    problem: str
    queue: list[Picture]
    max_waiting: int
    waiting_for: str
    seconds_left: float | None
    failed: list[Picture]
    pictures: list[Picture]
    total: int
    this_week: int
    deleted: list[Picture]
    used_gb: float
    free_gb: float | None
