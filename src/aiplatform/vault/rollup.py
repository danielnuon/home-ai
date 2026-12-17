"""Per-area rollups for Brain's Today and Areas pages (spec v2 section 7.3).

Built from one class's :class:`~aiplatform.vault.index.Index`; Brain merges the classes it
may show. Everything is derived from the index, so a rollup can always be rebuilt. Queue
tasks vr1-vr2 write the bodies; the shapes are here.
"""

from dataclasses import dataclass
from datetime import date
from typing import NoReturn

from aiplatform.vault.index import Index

OPEN_STATUSES = ("active", "waiting")
DUE_SOON_DAYS = 7
MAX_ITEMS = 50


@dataclass(frozen=True)
class Item:
    """One line on a rollup: the note, its title, an optional due date and a short detail."""

    rel: str
    title: str
    due: date | None = None
    detail: str = ""


@dataclass(frozen=True)
class AreaRollup:
    """What an area shows. Lists are sorted by due date (no date last), then by ``rel``."""

    area: str
    open_projects: tuple[Item, ...] = ()
    overdue: tuple[Item, ...] = ()
    due_soon: tuple[Item, ...] = ()
    waiting: tuple[Item, ...] = ()
    obligations: tuple[Item, ...] = ()
    last_activity: float | None = None


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def area_items(index: Index, area: str, today: date) -> AreaRollup:
    """The rollup for one area, read from ``index`` with ``?`` parameters only.

    - ``open_projects``: notes of type ``project`` with status in :data:`OPEN_STATUSES`;
      ``detail`` is the note's ``next_action`` or ``""``.
    - ``overdue``: notes of type ``project`` or ``task`` with a ``due`` before ``today`` and
      status not ``done`` or ``dropped`` (a missing status counts as open), plus open
      checklist tasks (``done`` 0) of notes in the area whose note ``due`` is before
      ``today``; a checklist task's ``rel`` is ``"<note rel>#L<line>"``, its ``title`` the task
      text and ``detail`` the note's title.
    - ``due_soon``: the same rules for ``due`` from ``today`` to ``today`` +
      :data:`DUE_SOON_DAYS` days, inclusive.
    - ``waiting``: notes with status ``waiting``; ``detail`` is ``next_action`` or ``""``.
    - ``obligations``: notes of type ``obligation`` with a ``due`` where ``due`` minus
      ``lead_days`` (missing: 0) is on or before ``today``; ``detail`` is ``"overdue"`` when
      ``due`` is before ``today``, else ``"due in N days"`` (``"due today"`` for 0).
    - ``last_activity``: the largest ``mtime`` of the area's notes, or None.

    Each list holds at most :data:`MAX_ITEMS` items after sorting.

    Args:
        index: One class's index.
        area: The area slug, matched exactly against the notes' ``area``.
        today: The date the rollup is for.

    Returns:
        The area's rollup.
    """
    _ = (index, area, today)
    _not_written("vr1-area-items")


def rollup(index: Index, today: date) -> dict[str, AreaRollup]:
    """Every area that has at least one note in ``index``, by area slug (sorted keys).

    Notes without an ``area`` are grouped under ``""``. Calls :func:`area_items` once per area.

    Args:
        index: One class's index.
        today: The date the rollup is for.

    Returns:
        Rollups by area.
    """
    _ = (index, today)
    _not_written("vr2-rollup")


def to_json(rollups: dict[str, AreaRollup]) -> dict[str, object]:
    """``rollup.json`` content: plain JSON types only (dates as ISO strings, tuples as lists).

    Shape: ``{"areas": {slug: {"open_projects": [{"rel", "title", "due", "detail"}...],
    "overdue": [...], "due_soon": [...], "waiting": [...], "obligations": [...],
    "last_activity": float | None}}}``; ``due`` is an ISO date string or None.

    Args:
        rollups: From :func:`rollup`.

    Returns:
        A dict ``json.dumps`` can write with ``allow_nan=False``.
    """
    _ = rollups
    _not_written("vr2-rollup")
