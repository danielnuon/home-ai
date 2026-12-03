"""Opening, migrating and backing up ``tasks.db`` (spec 23.1, 13.1).

The pipeline engine and tool server (user ``aitools``) are its only writers. WAL mode lets the
engine write while readers read; foreign keys are on for every connection.
"""

import os
import sqlite3
from pathlib import Path

from aiplatform.task_store.schema import MIGRATIONS

DEFAULT_PATH = Path("/var/lib/aiplatform/tasks/tasks.db")


class SchemaTooNewError(RuntimeError):
    """The database was migrated by newer code than this; refuse rather than guess."""


def schema_version(conn: sqlite3.Connection) -> int:
    """The applied migration count."""
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(conn: sqlite3.Connection) -> int:
    """Apply every migration not yet applied, each in its own transaction.

    Args:
        conn: An open connection to the store.

    Returns:
        The schema version after migrating.

    Raises:
        SchemaTooNewError: The database is at a version this code does not know.
    """
    current = schema_version(conn)
    if current > len(MIGRATIONS):
        msg = f"tasks.db is at version {current}; this code knows {len(MIGRATIONS)}"
        raise SchemaTooNewError(msg)
    for version, script in enumerate(MIGRATIONS[current:], start=current + 1):
        conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {version};\nCOMMIT;")
    return schema_version(conn)


def connect(path: Path) -> sqlite3.Connection:
    """Open the store with foreign keys on and a busy timeout, without migrating."""
    conn = sqlite3.connect(path, timeout=10.0, isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def open_store(path: Path = DEFAULT_PATH) -> sqlite3.Connection:
    """Create the file if needed (mode 600), switch to WAL and migrate to the latest schema."""
    if not path.exists():
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    conn = connect(path)
    conn.execute("PRAGMA journal_mode = WAL")
    migrate(conn)
    return conn


def backup(conn: sqlite3.Connection, destination: Path) -> None:
    """Copy the live database with SQLite's online backup (spec 13.1).

    Safe while writers are active: the copy is one consistent snapshot, which copying the file
    and skipping its ``-wal`` file is not (27.3, R-16).
    """
    with sqlite3.connect(destination) as target:
        conn.backup(target)
    target.close()
