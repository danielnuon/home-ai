"""Tests for snapshot_notes: reject restricted or unfamiliar databases before any row scan."""

import contextlib
import sqlite3

import pytest

from aiplatform.personal.store import RESTRICTED_APPLICATION_ID, migrate
from aiplatform.vault.migrate import MigrationError


def _setup_db(conn: sqlite3.Connection, app_id: int, user_version: int) -> None:
    """Apply schema migrations and set PRAGMAs on an in-memory database."""
    migrate(conn)
    conn.execute(f"PRAGMA application_id = {app_id}")
    conn.execute(f"PRAGMA user_version = {user_version}")


def _trace_callback(conn: sqlite3.Connection, queries: list[str]) -> None:
    """Set a trace callback that records every SQL query executed."""

    def _trace(sql: str) -> None:
        queries.append(sql)

    conn.set_trace_callback(_trace)


def _has_select(queries: list[str], tables: frozenset[str]) -> bool:
    """Return True if any query SELECTs from the given tables."""
    for q in queries:
        low = q.lower()
        for t in tables:
            if f"from {t}" in low or f"from {t} " in low or f"join {t}" in low:
                return True
    return False


@pytest.mark.parametrize(
    "app_id,user_version,desc",
    [
        (RESTRICTED_APPLICATION_ID, 0, "restricted app_id with version 0"),
        (RESTRICTED_APPLICATION_ID, 1, "restricted app_id with version 1"),
        (123, 0, "unfamiliar app_id 123 with version 0"),
        (0, 1, "app_id zero with version 1 (too new)"),
    ],
)
def test_restricted_db_raises_migration_error(
    app_id: int,
    user_version: int,
    desc: str,
) -> None:
    """Restricted or unfamiliar databases raise MigrationError before any row scan."""
    queries: list[str] = []
    with contextlib.closing(sqlite3.connect(":memory:")) as conn:
        _setup_db(conn, app_id, user_version)
        _trace_callback(conn, queries)
        # Insert a row to verify rollback does not affect caller changes
        conn.execute("CREATE TABLE test_table (id TEXT)")
        conn.execute("INSERT INTO test_table VALUES ('keep')")
        with pytest.raises(MigrationError):
            from aiplatform.vault.migration_source import snapshot_notes

            snapshot_notes(conn)
        # No SELECT against the five tracked tables
        assert not _has_select(queries, {"cases", "assets", "projects", "obligations", "leads"})
        # Caller's table still exists (no rollback)
        assert conn.execute("SELECT count(*) FROM test_table").fetchone()[0] == 1


def test_valid_empty_db_returns_empty_list() -> None:
    """A valid empty current database returns [] and stays open."""
    queries: list[str] = []
    with contextlib.closing(sqlite3.connect(":memory:")) as conn:
        _setup_db(conn, 0, 0)
        _trace_callback(conn, queries)
        from aiplatform.vault.migration_source import snapshot_notes

        result = snapshot_notes(conn)
        assert result == []
        assert conn.closed is False
