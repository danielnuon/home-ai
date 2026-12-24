"""Reminders and warranty dates for the brief.

Pure reads over one class's open index connection. The service decides who may ask.
Other tasks connect them.
"""

import re
import sqlite3
from collections.abc import Collection
from datetime import UTC, date, datetime, timedelta

from aiplatform.aivault import listings

NUDGE_AFTER_DAYS = 3
"""Tasks where the next step is the Owner's and nothing has happened for a while."""
NUDGE_UNTIL_DAYS = 14
"""From then on the weekly review lists it as stale."""
RENEWAL_DAYS = 30
"""Warranty dates to watch."""
EXTRAS_MAX = 50
"""Maximum number of rows returned."""

_STATUS_WAITING_ON_OWNER = re.compile(r"^- status: waiting_on_owner$", re.MULTILINE)
_WARRANTY_END = re.compile(r"^- warranty_end: (\d{4}-\d{2}-\d{2})", re.MULTILINE)


def nudges(
    conn: sqlite3.Connection,
    hidden_areas: Collection[str],
    today: date,
) -> list[dict[str, str]]:
    """Tasks where the next step is the Owner's and nothing has happened for a while.

    A row of ``notes`` with ``type = 'task'`` and ``status = 'active'`` that either has a
    ``next_action`` that is not empty, or has a line ``- status: waiting_on_owner`` in
    ``body`` (a case that came from the old database). It was last touched on the later of
    the date in ``updated`` (its first 10 characters, when set) and the UTC date of
    ``mtime``. Keep it when that date is at least ``NUDGE_AFTER_DAYS`` and less than
    ``NUDGE_UNTIL_DAYS`` days before ``today``. Each entry has ``rel``, ``title``, ``area``
    (``""`` when missing), and ``when`` (that date as ISO text). Sorted by ``when``, then
    ``title``.

    Args:
        conn: One class's index.
        hidden_areas: Area slugs whose notes are left out.
        today: The reference date.

    Returns:
        The nudged tasks.
    """
    hidden_clause = ""
    if hidden_areas:
        placeholders = ", ".join("?" for _ in hidden_areas)
        hidden_clause = f"AND (area IS NULL OR area NOT IN ({placeholders}))"

    rows = conn.execute(
        f"""
        SELECT rel, title, area, updated, mtime, next_action, body
        FROM notes
        WHERE type = 'task'
          AND status = 'active'
          {hidden_clause}
        """,
        list(hidden_areas) if hidden_areas else [],
    ).fetchall()

    results: list[dict[str, str]] = []
    for row in rows:
        rel, title, area, updated, mtime, next_action, body = row

        # Compute last touched date
        last_date: date | None = None
        if updated and len(updated) >= 10:
            try:
                last_date = datetime.strptime(updated[:10], "%Y-%m-%d").date()
            except ValueError:
                last_date = None

        mtime_date = datetime.fromtimestamp(mtime, tz=UTC).date()
        last_date = mtime_date if last_date is None else max(last_date, mtime_date)

        if last_date is None:
            continue

        # Check date range: at least NUDGE_AFTER_DAYS and less than NUDGE_UNTIL_DAYS
        delta = (today - last_date).days
        if delta < NUDGE_AFTER_DAYS or delta >= NUDGE_UNTIL_DAYS:
            continue

        # Check conditions: next_action not empty OR waiting_on_owner in body
        has_next_action = bool(next_action and next_action.strip())
        has_waiting = bool(_STATUS_WAITING_ON_OWNER.search(body))

        if not has_next_action and not has_waiting:
            continue

        results.append(
            {
                "rel": rel,
                "title": title[: listings.LISTED_TITLE_MAX],
                "area": area if area else "",
                "when": last_date.isoformat(),
            }
        )

    results.sort(key=lambda r: (r["when"], r["title"]))
    return results[:EXTRAS_MAX]


def renewals(
    conn: sqlite3.Connection,
    hidden_areas: Collection[str],
    today: date,
) -> list[dict[str, str]]:
    """Rows with ``type = 'asset'`` whose body has a warranty end date in range.

    Rows with ``type = 'asset'`` whose body has a line ``- warranty_end: YYYY-MM-DD``
    (anything after the date is ignored; the first line with a real date counts) between
    ``today - RENEWAL_DAYS`` and ``today + RENEWAL_DAYS`` days, both included. A status of
    ``done`` or ``dropped`` is left out. Same four keys, ``when`` is the end date, same
    order.

    Args:
        conn: One class's index.
        hidden_areas: Area slugs whose notes are left out.
        today: The reference date.

    Returns:
        The renewal rows.
    """
    hidden_clause = ""
    if hidden_areas:
        placeholders = ", ".join("?" for _ in hidden_areas)
        hidden_clause = f"AND (area IS NULL OR area NOT IN ({placeholders}))"

    rows = conn.execute(
        f"""
        SELECT rel, title, area, status, body
        FROM notes
        WHERE type = 'asset'
          AND (status IS NULL OR status NOT IN ('done', 'dropped'))
          {hidden_clause}
        """,
        list(hidden_areas) if hidden_areas else [],
    ).fetchall()

    results: list[dict[str, str]] = []
    for row in rows:
        rel, title, area, _status, body = row

        # Find first valid warranty_end date using finditer
        warranty_date = None
        for match in _WARRANTY_END.finditer(body):
            date_str = match.group(1)
            try:
                warranty_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except ValueError:
                continue
            if warranty_date is not None:
                break
        if warranty_date is None:
            continue

        # Check range: today - RENEWAL_DAYS to today + RENEWAL_DAYS, both included
        lower = today - timedelta(days=RENEWAL_DAYS)
        upper = today + timedelta(days=RENEWAL_DAYS)

        if warranty_date < lower or warranty_date > upper:
            continue

        results.append(
            {
                "rel": rel,
                "title": title[: listings.LISTED_TITLE_MAX],
                "area": area if area else "",
                "when": warranty_date.isoformat(),
            }
        )

    results.sort(key=lambda r: (r["when"], r["title"]))
    return results[:EXTRAS_MAX]
