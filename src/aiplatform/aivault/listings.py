"""Lists the vault service answers from one class's index: recent notes and brief notes.

Pure reads over an open index connection. The service decides who may ask and for which classes;
nothing here knows a caller. Queue tasks nl1 (recent) and bv1a (brief) write the bodies.
"""

import sqlite3
from typing import NoReturn

RECENT_FOLDERS = ("captures", "drafts")
"""Folders Brain may list newest first: what the Owner captured and what jobs drafted."""
RECENT_MAX = 30
BRIEF_TYPES = ("task", "project", "obligation")
BRIEF_CLOSED = ("done", "dropped", "someday")
BRIEF_MAX = 2_000


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def recent_notes(conn: sqlite3.Connection, folder: str) -> list[dict[str, object]]:
    """The newest notes in one folder: ``rel``, ``title``, ``area`` and ``written``.

    Newest file time first, then ``rel``; at most :data:`RECENT_MAX`. ``area`` is ``""`` when the
    note has none. ``written`` is the note's file time as an ISO 8601 UTC date-time with seconds.
    ``folder`` is compared as a whole path segment through a ``?`` parameter: ``drafts`` never
    matches ``drafts-old/``.

    Args:
        conn: One class's index.
        folder: One of :data:`RECENT_FOLDERS`.

    Returns:
        The notes.

    Raises:
        ValueError: Another folder.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = conn, folder
    _not_written("nl1-recent-notes")


def brief_notes(conn: sqlite3.Connection) -> list[dict[str, object]]:
    """Open notes the daily brief and weekly review look at.

    Notes whose type is in :data:`BRIEF_TYPES` and whose status is not in :data:`BRIEF_CLOSED` (a
    missing status counts as open), and open notes of type ``note`` under ``notes/leads/``.
    Sorted by ``rel``, at most :data:`BRIEF_MAX`. Each has ``rel``, ``type``, ``title``, ``area``
    (``""`` when missing), ``status``, ``due`` and ``updated`` (these three as stored, or None).

    Args:
        conn: One class's index.

    Returns:
        The notes; never a body.
    """
    _ = conn
    _not_written("bv1a-brief-notes")
