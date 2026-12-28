"""Tests for snapshot_notes with corrupt or invalid rows.

Offline contract tests for snapshot_notes using in-memory sqlite3 databases.
"""

import sqlite3

import pytest

from aiplatform.personal import store
from aiplatform.vault import migration_source


@pytest.fixture
def conn():
    """Create an in-memory database with the personal schema applied."""
    c = sqlite3.connect(":memory:", isolation_level=None)
    store.migrate(c)
    return c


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


class TestBadAssetDetails:
    """Assets with invalid details_json raise MigrationError at the right position."""

    def test_second_asset_bad_details_not_json(self, conn):
        """Second of two assets by id with details '[1]' raises at row 2."""
        _insert_principal(conn)
        _insert_asset(conn, "a", '{"wheels": 4}')
        _insert_asset(conn, "b", "[1]")

        with pytest.raises(
            migration_source.migrate.MigrationError,
            match=r"^assets row 2 in id order can't become a note$",
        ) as exc_info:
            migration_source.snapshot_notes(conn)
        assert exc_info.value.__cause__ is None
        assert conn.in_transaction is False

    def test_second_asset_bad_details_nan(self, conn):
        """Second of two assets by id with NaN in details raises at row 2."""
        _insert_principal(conn)
        _insert_asset(conn, "a", '{"wheels": 4}')
        _insert_asset(conn, "b", '{"wheels": NaN}')

        with pytest.raises(
            migration_source.migrate.MigrationError,
            match=r"^assets row 2 in id order can't become a note$",
        ) as exc_info:
            migration_source.snapshot_notes(conn)
        assert exc_info.value.__cause__ is None
        assert conn.in_transaction is False

    def test_second_asset_bad_details_repeated_key(self, conn):
        """Second of two assets by id with duplicate key raises at row 2."""
        _insert_principal(conn)
        _insert_asset(conn, "a", '{"wheels": 4}')
        _insert_asset(conn, "b", '{"wheels": 4, "wheels": 5}')

        with pytest.raises(
            migration_source.migrate.MigrationError,
            match=r"^assets row 2 in id order can't become a note$",
        ) as exc_info:
            migration_source.snapshot_notes(conn)
        assert exc_info.value.__cause__ is None
        assert conn.in_transaction is False


class TestBadObligationRule:
    """Obligations with a rule that is too long raise at the correct position."""

    def test_second_obligation_long_rule(self, conn):
        """Second of three obligations by id with a 600-char rule raises at row 2."""
        _insert_principal(conn)
        # First obligation: normal rule
        _insert_obligation(conn, "a", asset_id=None)
        # Second obligation: rule over 600 chars
        long_rule = "x" * 601
        conn.execute(
            "INSERT INTO obligations (id, domain, principal, title, rule, asset_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("b", "home", "me", "Obligation b", long_rule, None),
        )
        # Third obligation: normal rule
        _insert_obligation(conn, "c", asset_id=None)

        with pytest.raises(
            migration_source.migrate.MigrationError,
            match=r"^obligations row 2 in id order can't become a note$",
        ) as exc_info:
            migration_source.snapshot_notes(conn)
        assert exc_info.value.__cause__ is None
        assert conn.in_transaction is False


class TestUnknownDomain:
    """Rows with domains not in AREA_FOR_DOMAIN raise at the correct position."""

    def test_case_health_domain(self, conn):
        """A single case of domain 'health' raises at row 1."""
        _insert_principal(conn)
        conn.execute(
            "INSERT INTO cases (id, domain, principal, title, status, source, created, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("a", "health", "me", "Case a", "open", "owner", "2024-01-01", "2024-01-02"),
        )

        with pytest.raises(
            migration_source.migrate.MigrationError,
            match=r"^cases row 1 in id order can't become a note$",
        ) as exc_info:
            migration_source.snapshot_notes(conn)
        assert exc_info.value.__cause__ is None
        assert conn.in_transaction is False

    def test_case_zq_unknown_domain(self, conn):
        """A case whose domain is 'zq-unknown' (set by UPDATE) raises at row 1."""
        _insert_principal(conn)
        # Insert normally first, then update domain to unknown
        conn.execute(
            "INSERT INTO cases (id, domain, principal, title, status, source, created, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("a", "home", "me", "Case a", "open", "owner", "2024-01-01", "2024-01-02"),
        )
        conn.execute("UPDATE cases SET domain = 'zq-unknown' WHERE id = 'a'")

        with pytest.raises(
            migration_source.migrate.MigrationError,
            match=r"^cases row 1 in id order can't become a note$",
        ) as exc_info:
            migration_source.snapshot_notes(conn)
        assert exc_info.value.__cause__ is None
        assert conn.in_transaction is False


class TestTransactionAndState:
    """Verify transaction handling and that no changes remain after error."""

    def test_no_transaction_after_error(self, conn):
        """After snapshot_notes raises, the connection has no open transaction."""
        _insert_principal(conn)
        _insert_asset(conn, "a", "[1]")

        with pytest.raises(migration_source.migrate.MigrationError):
            migration_source.snapshot_notes(conn)
        assert conn.in_transaction is False

    def test_database_still_works_after_error(self, conn):
        """The database still works after snapshot_notes raises."""
        _insert_principal(conn)
        _insert_asset(conn, "a", "[1]")

        with pytest.raises(migration_source.migrate.MigrationError):
            migration_source.snapshot_notes(conn)

        # Database should still be usable
        _insert_asset(conn, "b", '{"wheels": 4}')
        result = migration_source._rows(conn)
        assert len(result) == 1
        assert result[0][0] == "assets"
        assert result[0][1]["id"] == "b"

    def test_no_changes_after_error(self, conn):
        """No rows remain from the bad insert after snapshot_notes raises."""
        _insert_principal(conn)
        _insert_asset(conn, "a", '{"wheels": 4}')
        _insert_asset(conn, "b", "[1]")

        with pytest.raises(migration_source.migrate.MigrationError):
            migration_source.snapshot_notes(conn)

        # Only the good row should remain
        result = migration_source._rows(conn)
        assert len(result) == 1
        assert result[0][1]["id"] == "a"

    def test_no_note_text_in_error(self, conn):
        """The error message contains no note text or exception details."""
        _insert_principal(conn)
        long_rule = "x" * 601
        conn.execute(
            "INSERT INTO obligations (id, domain, principal, title, rule, asset_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("b", "home", "me", "Obligation b", long_rule, None),
        )

        with pytest.raises(
            migration_source.migrate.MigrationError,
            match=r"^obligations row 2 in id order can't become a note$",
        ) as exc_info:
            migration_source.snapshot_notes(conn)
        # The error message should be exactly the sentinel, no note text
        assert exc_info.value.args[0] == "obligations row 2 in id order can't become a note"
