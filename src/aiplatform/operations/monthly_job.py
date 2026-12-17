"""The monthly close job (spec 20.9; schedule entry ``monthly-close``, the 1st at 08:00).

The scheduler daemon (root) reads ``personal-restricted.db`` read-only, closes the month that
just ended for every principal in the store, and files each close as Markdown in a root-only
folder. The job runs on the Mac with no model and no network, so restricted data never leaves
the restricted compartment (v2 §4: restricted is local only).

Filing is idempotent: a close already filed for a month and principal is left as it is, so a
re-run (``schedule.run``) never rewrites one. Files are written to a temporary name with mode
600 and moved into place, so a reader never sees half a file.
"""

import datetime as dt
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from aiplatform.personal.monthly import collect, render
from aiplatform.personal.restricted import RESTRICTED_PATH, Caller, read_restricted

MONTHLY_DIR = Path("/var/lib/aiplatform/restricted/monthly")
"""Root-only (700): one ``<YYYY-MM>-<principal id>.md`` per close."""

CALLER = Caller("monthly-close", restricted_scope=True)
"""The scheduled job itself: restricted scope, because no Owner is there to ask (20.9)."""

SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
"""A principal id that is safe as part of a file name; any other is skipped, never filed."""


def previous_month(today: dt.date) -> str:
    """The month before ``today`` as ``YYYY-MM`` (January gives December of the year before).

    Args:
        today: The run's local date.

    Returns:
        The month to close.
    """
    first = today.replace(day=1)
    return (first - dt.timedelta(days=1)).strftime("%Y-%m")


def principals(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """Every principal in the store as ``(id, display_name)``, sorted by id.

    Args:
        conn: The restricted store.

    Returns:
        The principals.
    """
    rows = conn.execute("SELECT id, display_name FROM principals ORDER BY id").fetchall()
    return [(str(row[0]), str(row[1])) for row in rows]


def write_private(target: Path, text: str) -> None:
    """Write ``text`` to ``target`` with mode 600, through a temporary file and a rename.

    Args:
        target: The final path; its folder must exist.
        text: The content.
    """
    temporary = target.with_name(f".{target.name}.tmp")
    temporary.unlink(missing_ok=True)
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, target)


def run_close(today: dt.date, *, path: Path = RESTRICTED_PATH, folder: Path = MONTHLY_DIR) -> str:
    """Close the previous month for every principal and file each close not filed yet.

    Args:
        today: The run's local date.
        path: The restricted store.
        folder: Where closes are filed; made with mode 700 if missing, and set to 700.

    Returns:
        A one-line summary for the schedule page.
    """
    conn = read_restricted(CALLER, path)
    if conn is None:
        return "No finance store yet; nothing to close."
    month = previous_month(today)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    written = kept = skipped = 0
    with closing(conn):
        for principal, name in principals(conn):
            if not SAFE_ID.fullmatch(principal):
                skipped += 1
                continue
            target = folder / f"{month}-{principal}.md"
            if target.exists():
                kept += 1
                continue
            write_private(target, render(collect(conn, principal, month), name))
            written += 1
    summary = f"Closed {month}: {written} filed, {kept} already filed"
    return summary + (f", {skipped} skipped (unsafe id)." if skipped else ".")
