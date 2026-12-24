"""Whether the internal ``personal.db`` tables have moved to the vault (spec v2 7.4, Phase 2).

The migration writes one marker file after every note has been read back and matched. From then
on the five tables in :data:`MOVED_TABLES` are read-only for one release: the records tool
refuses to write them, and the daily brief and weekly review read the vault instead. Taking the
marker away (at the desk, by hand) undoes the switch; the rows are never deleted by it.

The marker holds counts and a time, never a title, an id or a path. Queue task mg5 writes the
bodies.
"""

import json
import os
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

MARKER = Path("/var/lib/aiplatform/personal/vault-cutover.json")
MOVED_TABLES = ("assets", "cases", "leads", "obligations", "projects")
VERSION = 1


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
    try:
        os.lstat(marker)
    except FileNotFoundError:
        return False
    return True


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
    """  # noqa: DOC503
    # Validate counts keys
    if set(counts.keys()) != set(MOVED_TABLES):
        raise ValueError("counts keys must be exactly MOVED_TABLES")

    # Validate each count
    for key, value in counts.items():
        if isinstance(value, bool):
            raise ValueError(f"count for {key} is bool, not int")
        if not isinstance(value, int):
            raise ValueError(f"count for {key} is not int")
        if value < 0:
            raise ValueError(f"count for {key} is negative")

    # Validate when has timezone
    if when.tzinfo is None:
        raise ValueError("when must carry a time zone")

    total = sum(counts.values())
    sorted_counts = dict(sorted(counts.items()))

    data = {
        "version": VERSION,
        "migrated_at": when.isoformat(timespec="seconds"),
        "counts": sorted_counts,
        "total": total,
    }

    content = json.dumps(data)

    fd = os.open(
        marker,
        os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY,
        0o644,
    )
    try:
        os.fchmod(fd, 0o644)
        data_bytes = content.encode("utf-8")
        written = 0
        while written < len(data_bytes):
            written += os.write(fd, data_bytes[written:])
        os.fsync(fd)
    except:
        os.close(fd)
        os.unlink(marker)
        raise
    else:
        os.close(fd)
