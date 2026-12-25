"""Per-area rollups for Brain's Today and Areas pages (spec v2 section 7.3).

Built from one class's :class:`~aiplatform.vault.index.Index`; Brain merges the classes it
may show. Everything is derived from the index, so a rollup can always be rebuilt. Queue
tasks vr1-vr2 write the bodies; the shapes are here.
"""

from dataclasses import dataclass
from datetime import date, timedelta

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
    conn = index.conn
    rows = conn.execute(
        "SELECT rel, type, title, status, due, next_action, lead_days "
        "FROM notes WHERE COALESCE(area, '') = ?",
        (area,),
    ).fetchall()
    open_projects: list[Item] = []
    overdue: list[Item] = []
    due_soon: list[Item] = []
    waiting: list[Item] = []
    obligations: list[Item] = []
    soon_end = today + timedelta(days=DUE_SOON_DAYS)
    for rel, kind, title, status, due_text, next_action, lead_days in rows:
        due = date.fromisoformat(due_text) if due_text else None
        detail = next_action or ""
        if kind == "project" and status in OPEN_STATUSES:
            open_projects.append(Item(rel, title, due, detail))
        if status == "waiting":
            waiting.append(Item(rel, title, due, detail))
        if kind == "obligation" and due is not None:
            item = _obligation(rel, title, due, lead_days, today)
            if item is not None:
                obligations.append(item)
        if due is None or status in _CLOSED:
            continue
        bucket = overdue if due < today else due_soon if due <= soon_end else None
        if bucket is None:
            continue
        if kind in ("project", "task"):
            bucket.append(Item(rel, title, due, ""))
        for line, text in conn.execute(
            "SELECT line, text FROM tasks WHERE rel = ? AND done = 0 ORDER BY line", (rel,)
        ):
            bucket.append(Item(f"{rel}#L{line}", text, due, title))
    (last,) = conn.execute(
        "SELECT MAX(mtime) FROM notes WHERE COALESCE(area, '') = ?", (area,)
    ).fetchone()
    return AreaRollup(
        area=area,
        open_projects=_sorted(open_projects),
        overdue=_sorted(overdue),
        due_soon=_sorted(due_soon),
        waiting=_sorted(waiting),
        obligations=_sorted(obligations),
        last_activity=last,
    )


_CLOSED = ("done", "dropped")


def _obligation(rel: str, title: str, due: date, lead_days: int | None, today: date) -> Item | None:
    """An obligation's item once its lead time has started, else None.

    Args:
        rel: The note's path.
        title: The note's title.
        due: The obligation's due date.
        lead_days: Days of notice before ``due`` (None: 0).
        today: The date the rollup is for.

    Returns:
        The item, or None before the lead time starts.
    """
    days = (due - today).days
    if days > (lead_days or 0):
        return None
    if days < 0:
        detail = "overdue"
    elif days == 0:
        detail = "due today"
    else:
        detail = f"due in {days} days"
    return Item(rel, title, due, detail)


def _item_list(items: tuple[Item, ...]) -> list[dict[str, object]]:
    """Convert a tuple of Items to a list of dicts with JSON-serializable values."""
    return [
        {
            "rel": i.rel,
            "title": i.title,
            "due": i.due.isoformat() if i.due else None,
            "detail": i.detail,
        }
        for i in items
    ]


def _sorted(items: list[Item]) -> tuple[Item, ...]:
    """Items by due date (no date last), then ``rel``, cut to :data:`MAX_ITEMS`.

    Args:
        items: Unsorted items.

    Returns:
        The sorted, cut items.
    """
    items.sort(key=lambda i: (i.due is None, i.due or date.min, i.rel))
    return tuple(items[:MAX_ITEMS])


def rollup(index: Index, today: date) -> dict[str, AreaRollup]:
    """Every area that has at least one note in ``index``, by area slug (sorted keys).

    Notes without an ``area`` are grouped under ``""``. Calls :func:`area_items` once per area.

    Args:
        index: One class's index.
        today: The date the rollup is for.

    Returns:
        Rollups by area.
    """
    # The index stores a missing area as NULL, which neither sorts with text nor equals it.
    rows = index.conn.execute("SELECT DISTINCT COALESCE(area, '') FROM notes").fetchall()
    areas = {row[0] for row in rows}
    return {area: area_items(index, area, today) for area in sorted(areas)}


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
    return {
        "areas": {
            area: {
                "open_projects": _item_list(ar.open_projects),
                "overdue": _item_list(ar.overdue),
                "due_soon": _item_list(ar.due_soon),
                "waiting": _item_list(ar.waiting),
                "obligations": _item_list(ar.obligations),
                "last_activity": ar.last_activity,
            }
            for area, ar in rollups.items()
        }
    }
