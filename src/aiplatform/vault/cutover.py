"""Whether the internal ``personal.db`` tables have moved to the vault (spec v2 7.4, Phase 2).

The migration writes one marker file after every note has been read back and matched. From then
on the five tables in :data:`MOVED_TABLES` are read-only for one release: the records tool
refuses to write them, and the daily brief and weekly review read the vault instead. Taking the
marker away (at the desk, by hand) undoes the switch; the rows are never deleted by it.

The marker holds counts and a time, never a title, an id or a path. Queue task mg5 writes the
bodies.
"""

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import NoReturn

MARKER = Path("/var/lib/aiplatform/personal/vault-cutover.json")
MOVED_TABLES = ("assets", "cases", "leads", "obligations", "projects")
VERSION = 1


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def moved(marker: Path = MARKER) -> bool:
    """Whether the switch has happened: anything exists at ``marker``, even a broken file.

    Uses ``os.lstat``, so a dangling link counts as existing. Only ``FileNotFoundError`` means
    False; any other error (no permission, say) is raised, so a caller that can't tell never
    writes to a table that may have moved.

    Args:
        marker: The marker file.

    Returns:
        True once the marker exists.
    """
    _ = marker
    _not_written("mg5-cutover-marker")


def write_marker(counts: Mapping[str, int], when: datetime, marker: Path = MARKER) -> None:
    """Create the marker, never replacing one.

    The file is JSON: ``{"version": 1, "migrated_at": <when, ISO 8601 with seconds>, "counts":
    {<table>: <n>, ...}, "total": <sum>}`` with the tables sorted. It is opened with
    ``O_CREAT | O_EXCL | O_NOFOLLOW`` and mode ``0o644``, written whole, flushed with
    ``os.fsync`` and closed. If writing fails, the partial file is removed and the error raised.

    Args:
        counts: Notes written per table; the keys must be exactly :data:`MOVED_TABLES`.
        when: The time to record; it must carry a time zone.
        marker: The marker file.

    Raises:
        ValueError: Other keys, a count that is negative or not an int, or a naive ``when``.
        FileExistsError: The marker is already there.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = counts, when, marker
    _not_written("mg5-cutover-marker")
