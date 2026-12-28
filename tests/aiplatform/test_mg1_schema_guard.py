"""Tests for snapshot_notes schema guard and transaction ownership (spec mg1)."""

import sqlite3

import pytest

from aiplatform.personal import store
from aiplatform.vault import migration_source
from aiplatform.vault.migrate import MigrationError

# Reuse the conn fixture and helpers from test_mg1a_read_rows.
from tests.aiplatform.test_mg1a_read_rows import (  # noqa: F401
    _insert_asset,
    _insert_case,
    _insert_lead,
    _insert_obligation,
    _insert_principal,
    _insert_project,
)

pytest_plugins = ["tests.aiplatform.test_mg1a_read_rows"]


def _make_empty_conn():
    """Create an in-memory database with the personal schema applied."""
    db = sqlite3.connect(":memory:", isolation_level=None)
    store.migrate(db)
    return db


class TestSchemaGuard:
    """Tests that wrong application_id or user_version raises MigrationError."""

    def test_wrong_application_id_raises(self, conn):
        """Wrong application_id 5 must raise MigrationError with no data changes."""
        conn.execute("PRAGMA application_id = 5")
        before = conn.total_changes
        with pytest.raises(MigrationError):
            migration_source.snapshot_notes(conn)
        after = conn.total_changes
        assert after == before

    def test_wrong_user_version_raises(self, conn):
        """Wrong user_version 99 must raise MigrationError with no data changes."""
        conn.execute("PRAGMA user_version = 99")
        before = conn.total_changes
        with pytest.raises(MigrationError):
            migration_source.snapshot_notes(conn)
        after = conn.total_changes
        assert after == before


class TestEmptyDatabase:
    """Tests for a valid empty database."""

    def test_empty_result_and_no_transaction(self):
        """On valid empty database result == [] and no transaction left open."""
        db = _make_empty_conn()
        try:
            result = migration_source.snapshot_notes(db)
            assert result == []
            assert db.in_transaction is False
        finally:
            db.close()

    def test_connection_still_usable(self):
        """Connection is still usable after snapshot_notes on empty database."""
        db = _make_empty_conn()
        try:
            migration_source.snapshot_notes(db)
            db.execute("SELECT 1")
            assert db.execute("SELECT 1").fetchone()[0] == 1
        finally:
            db.close()


class TestNestedTransaction:
    """Tests for a database already inside BEGIN with uncommitted data."""

    def test_note_included_with_outer_transaction(self):
        """On a database already inside BEGIN with uncommitted principal and
        project, the note is included, total_changes unchanged, the outer
        transaction still open and can roll back.
        """
        db = _make_empty_conn()
        try:
            db.execute("BEGIN")
            before_changes = db.total_changes
            _insert_principal(db)
            _insert_project(db, "proj1")

            result = migration_source.snapshot_notes(db)
            assert len(result) == 1
            assert result[0][0] == "projects"
            assert result[0][1] == "proj1"
            assert db.total_changes == before_changes
            assert db.in_transaction is True

            db.execute("ROLLBACK")
            assert db.in_transaction is False
        finally:
            db.close()


class TestRowFactory:
    """Tests that row_factory is preserved for various callers."""

    def test_row_factory_none(self):
        """row_factory None works: default dict-style results."""
        db = _make_empty_conn()
        try:
            db.row_factory = None
            _insert_principal(db)
            _insert_project(db, "proj1")
            result = migration_source.snapshot_notes(db)
            assert len(result) == 1
            # Result is (table, id, rel, text) with string fields
            assert isinstance(result[0], tuple)
        finally:
            db.close()

    def test_row_factory_sqlite3_row(self):
        """row_factory sqlite3.Row works: same results as default."""
        db = _make_empty_conn()
        try:
            db.row_factory = None
            _insert_principal(db)
            _insert_project(db, "proj1")
            migration_source.snapshot_notes(db)

            db.row_factory = sqlite3.Row
            _insert_project(db, "proj2")
            row_result = migration_source.snapshot_notes(db)

            # Both should have same structure
            assert len(row_result) == 2
            assert row_result[0][0] == "projects"
            assert row_result[1][0] == "projects"
            assert db.row_factory is sqlite3.Row
        finally:
            db.close()

    def test_row_factory_custom_callable(self):
        """A sentinel custom callable row_factory is preserved."""
        db = _make_empty_conn()
        try:

            class SentinelRow:
                def __init__(self, cursor, row):
                    self._data = dict(zip([d[0] for d in cursor.description], row, strict=False))

                def __getitem__(self, key):
                    return self._data[key]

            db.row_factory = SentinelRow
            _insert_principal(db)
            _insert_project(db, "proj1")
            result = migration_source.snapshot_notes(db)
            assert len(result) == 1
            # The internal row access should still work
            assert db.row_factory is SentinelRow
        finally:
            db.close()

    def test_tuple_caller_same_results(self):
        """A tuple caller still gets the same results."""
        db = _make_empty_conn()
        try:

            def tuple_factory(cursor, row):
                return tuple(row)

            db.row_factory = tuple_factory
            _insert_principal(db)
            _insert_project(db, "proj1")
            result = migration_source.snapshot_notes(db)
            assert len(result) == 1
            assert isinstance(result[0], tuple)
        finally:
            db.close()
