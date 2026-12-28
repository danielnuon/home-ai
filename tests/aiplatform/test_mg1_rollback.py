"""Tests for snapshot_notes transaction rollback behaviour (spec mg1et).

Offline contract tests only for snapshot_notes. Uses in-memory sqlite3
databases with the public schema. Reuses conn, _insert_principal and the
required _insert_* helpers from tests.aiplatform.test_mg1a_read_rows.
"""

import sqlite3

import pytest

from aiplatform.personal import store
from aiplatform.vault import migration_source
from aiplatform.vault.migrate import MigrationError


@pytest.fixture
def conn():
    """Create an in-memory database with the personal schema applied."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    store.migrate(conn)
    return conn


def _insert_principal(conn):
    """Insert the principal ``me`` with relationship ``self``."""
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES (?, ?, ?)",
        ("me", "Me", "self"),
    )


def _insert_asset(conn, asset_id, details_json):
    """Insert an asset row."""
    conn.execute(
        "INSERT INTO assets (id, domain, principal, kind, name, details_json, warranty_end) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (asset_id, "home", "me", "vehicle", "My Car", details_json, "2025-01-01"),
    )


def _insert_case(conn, case_id):
    """Insert a case row."""
    conn.execute(
        "INSERT INTO cases (id, domain, principal, title, status, source, created, updated) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (case_id, "home", "me", "Case " + case_id, "open", "owner", "2024-01-01", "2024-01-02"),
    )


def _insert_obligation(conn, oblig_id, asset_id=None):
    """Insert an obligation row."""
    conn.execute(
        "INSERT INTO obligations (id, domain, principal, title, rule, asset_id) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (oblig_id, "home", "me", "Obligation " + oblig_id, "do-it", asset_id),
    )


def _insert_project(conn, proj_id):
    """Insert a project row."""
    conn.execute(
        "INSERT INTO projects (id, domain, principal, name, status, created, updated) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (proj_id, "business", "me", "Project " + proj_id, "active", "2024-01-01", "2024-01-02"),
    )


def _insert_lead(conn, lead_id):
    """Insert a lead row."""
    conn.execute(
        "INSERT INTO leads (id, domain, principal, name, status, created, updated) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (lead_id, "business", "me", "Lead " + lead_id, "open", "2024-01-01", "2024-01-02"),
    )


def _normalize_sql(sql: str) -> str:
    """Lower-case and collapse whitespace for comparison."""
    import re

    sql = sql.lower()
    sql = re.sub(r"\s+", " ", sql).strip()
    return sql


class TestNoOpenTransaction:
    """When caller has no open transaction, check BEGIN/ROLLBACK/COMMIT behaviour."""

    def test_begin_happens_before_selecting_five_tables(self, conn):
        """Before the call no transaction: BEGIN should appear before the SELECTs."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')
        _insert_case(conn, "c1")

        statements: list[str] = []
        conn.set_trace_callback(statements.append)

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        normalized = [_normalize_sql(s) for s in statements]
        begin_idx = None
        for i, stmt in enumerate(normalized):
            if stmt.startswith("begin"):
                begin_idx = i
                break
        assert begin_idx is not None, "BEGIN must appear in traced statements"

        # All SELECTs from the five tables must appear after BEGIN
        tables = ["assets", "cases", "leads", "obligations", "projects"]
        for table in tables:
            select_stmt = f"select * from {table} order by id"
            found_after_begin = False
            for stmt in normalized[begin_idx + 1 :]:
                if select_stmt in stmt:
                    found_after_begin = True
                    break
            assert found_after_begin, f"SELECT from {table} must appear after BEGIN"

    def test_failure_produces_rollback(self, conn):
        """On failure ROLLBACK should appear in traced statements."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        statements: list[str] = []
        conn.set_trace_callback(statements.append)

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        normalized = [_normalize_sql(s) for s in statements]
        rollback_found = any(stmt.startswith("rollback") for stmt in normalized)
        assert rollback_found, "ROLLBACK must appear in traced statements on failure"

    def test_no_commit_on_failure(self, conn):
        """On failure no COMMIT should appear in traced statements."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        statements: list[str] = []
        conn.set_trace_callback(statements.append)

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        normalized = [_normalize_sql(s) for s in statements]
        commit_found = any(stmt.startswith("commit") for stmt in normalized)
        assert not commit_found, "COMMIT must not appear in traced statements on failure"

    def test_no_open_transaction_after_failure(self, conn):
        """After failure conn.in_transaction must be False."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        assert conn.in_transaction is False

    def test_rows_still_there_after_failure(self, conn):
        """Rows inserted before failure must still be in the database."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')
        _insert_case(conn, "c1")

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        # Rows should still be there because the transaction was rolled back
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM assets")
        assert cur.fetchone()[0] == 1
        cur.execute("SELECT COUNT(*) FROM cases")
        assert cur.fetchone()[0] == 1


class TestOuterTransaction:
    """When caller has an open transaction, verify the caller's transaction is untouched."""

    def test_failure_does_not_begin_caller_transaction(self, conn):
        """When caller already has a transaction, no additional BEGIN should appear."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        conn.execute("BEGIN")
        assert conn.in_transaction is True

        statements: list[str] = []
        conn.set_trace_callback(statements.append)

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        normalized = [_normalize_sql(s) for s in statements]
        begin_count = sum(1 for stmt in normalized if stmt.startswith("begin"))
        # When caller already has a transaction, no new BEGIN should be issued
        assert begin_count == 0, (
            "No additional BEGIN should appear when caller has open transaction"
        )

    def test_failure_does_not_commit_caller_transaction(self, conn):
        """On failure no COMMIT should appear in traced statements."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        conn.execute("BEGIN")
        assert conn.in_transaction is True

        statements: list[str] = []
        conn.set_trace_callback(statements.append)

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        normalized = [_normalize_sql(s) for s in statements]
        commit_found = any(stmt.startswith("commit") for stmt in normalized)
        assert not commit_found, "COMMIT must not appear in traced statements on failure"

    def test_failure_does_not_rollback_caller_transaction(self, conn):
        """On failure no ROLLBACK should appear in traced statements."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        conn.execute("BEGIN")
        assert conn.in_transaction is True

        statements: list[str] = []
        conn.set_trace_callback(statements.append)

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        normalized = [_normalize_sql(s) for s in statements]
        rollback_found = any(stmt.startswith("rollback") for stmt in normalized)
        assert not rollback_found, "ROLLBACK must not appear in traced statements on failure"

    def test_caller_transaction_still_open_after_failure(self, conn):
        """After failure the caller's transaction must still be open."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        conn.execute("BEGIN")
        assert conn.in_transaction is True

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        assert conn.in_transaction is True

    def test_caller_can_rollback_uncommitted_change(self, conn):
        """Caller can still rollback their own uncommitted change after failure."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        conn.execute("BEGIN")

        # Make an uncommitted change
        conn.execute(
            "INSERT INTO assets (id, domain, principal, kind, name, details_json, warranty_end) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("a2", "home", "me", "vehicle", "My Bike", '{"wheels": 2}', "2025-06-01"),
        )

        statements: list[str] = []
        conn.set_trace_callback(statements.append)

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        # The caller's uncommitted change should still be there
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM assets WHERE id = 'a2'")
        assert cur.fetchone()[0] == 1

        # Now rollback the caller's transaction
        conn.execute("ROLLBACK")

        # The uncommitted change should be gone
        cur.execute("SELECT COUNT(*) FROM assets WHERE id = 'a2'")
        assert cur.fetchone()[0] == 0

        # Original asset should still be there
        cur.execute("SELECT COUNT(*) FROM assets WHERE id = 'a1'")
        assert cur.fetchone()[0] == 1

    def test_migration_error_raised(self, conn):
        """The function must raise MigrationError on failure (once implemented)."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        with pytest.raises(MigrationError):
            migration_source.snapshot_notes(conn)

    def test_total_changes_unchanged_after_failure(self, conn):
        """conn.total_changes must be unchanged after failure with outer transaction."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        conn.execute("BEGIN")
        initial_changes = conn.total_changes

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        assert conn.total_changes == initial_changes

    def test_outer_transaction_still_valid_after_failure(self, conn):
        """The caller's outer transaction must still accept operations after failure."""
        _insert_principal(conn)
        _insert_asset(conn, "a1", '{"wheels": 4}')

        conn.execute("BEGIN")

        statements: list[str] = []
        conn.set_trace_callback(statements.append)

        with pytest.raises(NotImplementedError):
            migration_source.snapshot_notes(conn)

        # The caller's transaction should still be usable
        conn.execute(
            "INSERT INTO cases (id, domain, principal, title, status, source, created, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("c2", "home", "me", "Case c2", "open", "owner", "2024-01-01", "2024-01-02"),
        )

        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM cases")
        assert cur.fetchone()[0] == 1

        conn.execute("ROLLBACK")
