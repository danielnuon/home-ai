"""Lists the vault service answers from one class's index: recent notes and brief notes.

Pure reads over an open index connection. The service decides who may ask and for which classes;
nothing here knows a caller. Queue tasks nl1 (recent) and bv1a (brief) write the bodies.
"""

import sqlite3
from collections.abc import Collection
from typing import NoReturn

RECENT_FOLDERS = ("captures", "drafts")
"""Folders Brain may list newest first: what the Owner captured and what jobs drafted."""
RECENT_MAX = 30
BRIEF_TYPES = ("task", "project", "obligation")
BRIEF_CLOSED = ("done", "dropped", "someday")
BRIEF_MAX = 2_000
LISTED_TITLE_MAX = 120
"""Longer titles are cut: a note may be 1 MB on one line."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def recent_notes(
    conn: sqlite3.Connection, folder: str, hidden_areas: Collection[str]
) -> list[dict[str, object]]:
    """The newest notes in one folder: ``rel``, ``title``, ``area`` and ``written``.

    Newest file time first, then ``rel``; at most :data:`RECENT_MAX`, counted after the notes in
    ``hidden_areas`` are left out. ``title`` is cut to :data:`LISTED_TITLE_MAX` characters.
    ``area`` is ``""`` when the note has none. ``written`` is the note's file time as an ISO 8601
    UTC date-time with seconds. ``folder`` is compared as a whole path segment through a ``?``
    parameter: ``drafts`` never matches ``drafts-old/``.

    Args:
        conn: One class's index.
        folder: One of :data:`RECENT_FOLDERS`.
        hidden_areas: Area slugs whose notes are left out (the restricted areas).

    Returns:
        The notes.

    Raises:
        ValueError: Another folder.
    """
    if folder not in RECENT_FOLDERS:
        raise ValueError(f"unknown folder {folder!r}")

    folder_prefix = folder + "/"
    prefix_len = len(folder_prefix)

    # Build the WHERE clause for hidden areas
    if hidden_areas:
        area_clause = (
            " AND (area IS NULL OR area NOT IN (" + ", ".join("?" for _ in hidden_areas) + "))"
        )
    else:
        area_clause = ""

    sql = (
        "SELECT rel, title, area, mtime FROM notes "
        "WHERE substr(rel, 1, ?) = ?"
        f"{area_clause}"
        " ORDER BY mtime DESC, rel"
        f" LIMIT {RECENT_MAX}"
    )

    params: list[object] = [prefix_len, folder_prefix]
    if hidden_areas:
        params.extend(hidden_areas)

    rows = conn.execute(sql, params).fetchall()

    from datetime import UTC, datetime

    result: list[dict[str, object]] = []
    for rel, title, area, mtime in rows:
        result.append(
            {
                "rel": rel,
                "title": title[:LISTED_TITLE_MAX],
                "area": area if area is not None else "",
                "written": datetime.fromtimestamp(mtime, UTC).isoformat(timespec="seconds"),
            }
        )

    return result


def brief_notes(conn: sqlite3.Connection, hidden_areas: Collection[str]) -> list[dict[str, object]]:
    """Open notes the daily brief and weekly review look at.

    Notes whose type is in :data:`BRIEF_TYPES` and whose status is not in :data:`BRIEF_CLOSED` (a
    missing status counts as open), and open notes of type ``note`` under ``notes/leads/``.
    Sorted by ``rel``, at most :data:`BRIEF_MAX`, counted after the notes in ``hidden_areas`` are
    left out. Each has ``rel``, ``type``, ``title`` (cut as in :func:`recent_notes`), ``area``
    (``""`` when missing), ``status``, ``due`` and ``updated`` (these three as stored, or None).

    Args:
        conn: One class's index.
        hidden_areas: Area slugs whose notes are left out (the restricted areas).

    Returns:
        The notes; never a body.
    """
    _ = conn, hidden_areas
    _not_written("bv1a-brief-notes")
