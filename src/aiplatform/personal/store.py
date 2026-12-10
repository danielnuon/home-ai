"""Opening ``personal.db`` and writing its records with history and undo (spec 20.12, 23.5).

Every write to a tracked table goes through `Records`, which stores the row and a
``record_history`` row (before, after, actor, tier, time) in one transaction, so no change is
left without its history. ``undo_last`` reverts the newest automatic change that has not been
reverted, by writing the before-state back as a change of its own and pointing the original's
``reverted_by`` at it; it refuses when the record has changed since, rather than overwrite a
later edit. Calendar changes are reversed through the connector (Phase 9's connector service),
which calls this for the record side.

Table and column names never come from callers unchecked: a table must be in ``TRACKED`` and
every column must exist in it, so values are the only thing bound into SQL.
"""

import json
import os
import sqlite3
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiplatform.personal.schema import MIGRATIONS, TRACKED

DEFAULT_PATH = Path("/var/lib/aiplatform/personal/personal.db")

Row = dict[str, Any]

OWNER = "owner"
"""The actor for the Owner's own edits; ``undo_last`` reverts only other actors' changes."""


class SchemaTooNewError(RuntimeError):
    """The database was migrated by newer code than this; refuse rather than guess."""


class RecordError(ValueError):
    """A write named an unknown table, column or record."""


class UndoConflictError(RuntimeError):
    """The record changed after the change being undone, so undo would lose a later edit."""


def utc_now() -> str:
    """The current time as UTC ISO 8601 with seconds (spec 23)."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def migrate(conn: sqlite3.Connection, migrations: tuple[str, ...] = MIGRATIONS) -> int:
    """Apply every migration not yet applied, each in its own transaction.

    Args:
        conn: An open connection.
        migrations: The file's migration list; ``personal-restricted.db`` passes its own.

    Returns:
        The schema version after migrating.

    Raises:
        SchemaTooNewError: The database is at a version this code does not know.
    """
    current = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if current > len(migrations):
        msg = f"database is at version {current}; this code knows {len(migrations)}"
        raise SchemaTooNewError(msg)
    for version, script in enumerate(migrations[current:], start=current + 1):
        conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {version};\nCOMMIT;")
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


RESTRICTED_APPLICATION_ID = 0x52535452
"""``PRAGMA application_id`` of ``personal-restricted.db`` ("RSTR"); ``personal.db`` keeps 0."""


class WrongStoreError(RuntimeError):
    """The file is the other personal database (internal opened as restricted or the reverse)."""


def open_store(path: Path = DEFAULT_PATH) -> sqlite3.Connection:
    """Create the file if needed (mode 600), switch to WAL, turn on foreign keys and migrate.

    Args:
        path: The ``personal.db`` file.

    Returns:
        An autocommit connection.

    Raises:
        WrongStoreError: The file is ``personal-restricted.db`` (decision 232).
    """
    conn = connect(path)
    if application_id(conn) == RESTRICTED_APPLICATION_ID:
        conn.close()
        raise WrongStoreError(f"{path} is the restricted store; open it with open_restricted")
    migrate(conn)
    return conn


def connect(path: Path) -> sqlite3.Connection:
    """Create the file if needed (mode 600) and connect with WAL and foreign keys, unmigrated."""
    if not path.exists():
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    conn = sqlite3.connect(path, timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def application_id(conn: sqlite3.Connection) -> int:
    """The file's ``PRAGMA application_id``."""
    return int(conn.execute("PRAGMA application_id").fetchone()[0])


class Records:
    """Writes to the tracked tables, each with its history row, and the undo of 20.12."""

    def __init__(self, conn: sqlite3.Connection, *, clock: Callable[[], str] = utc_now,
                 tracked: frozenset[str] = TRACKED) -> None:  # fmt: skip
        """Write through ``conn`` (autocommit mode, as `open_store` returns it).

        Args:
            conn: The open store.
            clock: Gives the time for history rows.
            tracked: The tables writes may name; the restricted store passes its own.
        """
        self.conn = conn
        self.tracked = tracked
        self.conn.row_factory = sqlite3.Row
        self._clock = clock
        self._columns: dict[str, tuple[str, ...]] = {}

    def now(self) -> str:
        """The time from this writer's clock, for ``updated`` columns."""
        return self._clock()

    def columns(self, table: str) -> tuple[str, ...]:
        """The columns of a tracked table.

        Args:
            table: A tracked table name.

        Returns:
            The column names for the table.

        Raises:
            RecordError: The table is not tracked.
        """
        if table not in self.tracked:
            raise RecordError(f"not a tracked table: {table}")
        if table not in self._columns:
            info = self.conn.execute(f"PRAGMA table_info({table})").fetchall()
            self._columns[table] = tuple(r["name"] for r in info)
        return self._columns[table]

    def _check(self, table: str, values: Row) -> None:
        unknown = set(values) - set(self.columns(table))
        if unknown:
            raise RecordError(f"unknown columns for {table}: {sorted(unknown)}")

    def get(self, table: str, record_id: str) -> Row | None:
        """The record, or None when there is none."""
        self.columns(table)
        row = self.conn.execute(f"SELECT * FROM {table} WHERE id = ?", (record_id,)).fetchone()
        return dict(row) if row is not None else None

    def insert(self, table: str, values: Row, *, actor: str, tier: str = "T1") -> str:
        """Add a record; an ``id`` is made when ``values`` has none. Returns the id.

        Raises `RecordError` for an unknown table or column.

        Args:
            table: A tracked table name.
            values: The row data to insert.
            actor: Who made the change, as the history row records it.
            tier: The action tier, T1 by default.

        Returns:
            The id of the inserted record.
        """
        row = {"id": uuid.uuid4().hex, **values}
        self._check(table, row)
        with self._transaction():
            self._insert_row(table, row)
            after = self.get(table, row["id"])
            self._history(table, row["id"], None, after, actor, tier)
        return str(row["id"])

    def update(self, table: str, record_id: str, changes: Row, *, actor: str,
               tier: str = "T1") -> Row:  # fmt: skip
        """Change some columns of a record and return it as it now is.

        Args:
            table: A tracked table name.
            record_id: The record to update.
            changes: The columns to change.
            actor: Who made the change, as the history row records it.
            tier: The action tier, T1 by default.

        Returns:
            The record as it now is.

        Raises:
            RecordError: Unknown table, column, record, or an attempt to change the id.
        """
        self._check(table, changes)
        if "id" in changes:
            raise RecordError("a record's id cannot change")
        with self._transaction():
            before = self._require(table, record_id)
            self._set_row(table, record_id, changes)
            after = self._require(table, record_id)
            self._history(table, record_id, before, after, actor, tier)
        return after

    def delete(self, table: str, record_id: str, *, actor: str, tier: str = "T1") -> None:
        """Remove a record, keeping it in its history row.

        Raises `RecordError` for an unknown table or record.

        Args:
            table: A tracked table name.
            record_id: The record to delete.
            actor: Who made the change, as the history row records it.
            tier: The action tier, T1 by default.
        """
        with self._transaction():
            before = self._require(table, record_id)
            self.conn.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,))
            self._history(table, record_id, before, None, actor, tier)

    def history(self, table: str, record_id: str) -> list[Row]:
        """The record's history rows, oldest first, with before and after decoded."""
        rows = self.conn.execute(
            "SELECT * FROM record_history WHERE table_name = ? AND record_id = ? ORDER BY id",
            (table, record_id),
        ).fetchall()
        return [_decoded(r) for r in rows]

    def undo_last(self, *, actor: str = "undo") -> Row | None:
        """Revert the newest automatic T1 change not yet reverted (20.12).

        Changes by the Owner and earlier reverts (written by ``actor``) are never picked.

        Args:
            actor: The actor for the undo, "undo" by default.

        Returns:
            The history row the revert wrote, or None when there is nothing to undo.

        Raises:
            UndoConflictError: The record changed after that change.
        """
        with self._transaction():
            row = self.conn.execute(
                "SELECT * FROM record_history WHERE reverted_by IS NULL AND tier = 'T1'"
                " AND actor NOT IN (?, ?) ORDER BY id DESC LIMIT 1",
                (OWNER, actor),
            ).fetchone()
            if row is None:
                return None
            target = _decoded(row)
            table, record_id = target["table_name"], target["record_id"]
            current = self.get(table, record_id)
            if current != target["after"]:
                raise UndoConflictError(f"{table} {record_id} changed after history {row['id']}")
            before = target["before"]
            if before is None:
                self.conn.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,))
            elif current is None:
                self._insert_row(table, before)
            else:
                self._set_row(table, record_id, {k: v for k, v in before.items() if k != "id"})
            revert_id = self._history(table, record_id, current, before, actor, "T1")
            self.conn.execute(
                "UPDATE record_history SET reverted_by = ? WHERE id = ?", (revert_id, row["id"])
            )
            written = self.conn.execute(
                "SELECT * FROM record_history WHERE id = ?", (revert_id,)
            ).fetchone()
        return _decoded(written)

    def _require(self, table: str, record_id: str) -> Row:
        row = self.get(table, record_id)
        if row is None:
            raise RecordError(f"no {table} record {record_id}")
        return row

    def _insert_row(self, table: str, row: Row) -> None:
        names = list(row)
        marks = ", ".join("?" for _ in names)
        self.conn.execute(
            f"INSERT INTO {table} ({', '.join(names)}) VALUES ({marks})",
            [row[n] for n in names],
        )

    def _set_row(self, table: str, record_id: str, changes: Row) -> None:
        if not changes:
            return
        assignments = ", ".join(f"{name} = ?" for name in changes)
        self.conn.execute(
            f"UPDATE {table} SET {assignments} WHERE id = ?", [*changes.values(), record_id]
        )

    def _history(  # noqa: PLR0913, PLR0917 -- one history row's fields
        self, table: str, record_id: str, before: Row | None, after: Row | None,
                 actor: str, tier: str) -> int:  # fmt: skip
        cursor = self.conn.execute(
            "INSERT INTO record_history"
            " (table_name, record_id, before_json, after_json, actor, tier, time)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (table, record_id, _encoded(before), _encoded(after), actor, tier, self._clock()),
        )
        return int(cursor.lastrowid or 0)

    def transaction(self) -> "_Transaction":
        """One transaction around several writes; each write inside joins it (decision 232)."""
        return _Transaction(self.conn)

    def _transaction(self) -> "_Transaction":
        return _Transaction(self.conn)


class _Transaction:
    """BEGIN IMMEDIATE ... COMMIT, or ROLLBACK when the block raises.

    Inside a transaction that is already open, it joins it: the outermost block commits or rolls
    back, so a failure anywhere undoes every write of the batch.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.outer = False

    def __enter__(self) -> None:
        self.outer = not self.conn.in_transaction
        if self.outer:
            self.conn.execute("BEGIN IMMEDIATE")

    def __exit__(self, kind: object, *_: object) -> None:
        if self.outer:
            self.conn.execute("COMMIT" if kind is None else "ROLLBACK")


def _encoded(row: Row | None) -> str | None:
    return None if row is None else json.dumps(row, sort_keys=True)


def _decoded(row: sqlite3.Row) -> Row:
    out = dict(row)
    before, after = out.pop("before_json"), out.pop("after_json")
    out["before"] = json.loads(before) if before else None
    out["after"] = json.loads(after) if after else None
    return out
