"""Tests for _details and _rows helpers in migration_source (spec mg1a)."""

import json
import sqlite3

import pytest

from aiplatform.personal import store
from aiplatform.vault import migration_source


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


class TestDetails:
    """Tests for _details helper."""

    def test_null_values_omitted(self):
        """Null values are left out of the result."""
        text = json.dumps({"make": "Acme", "year": 2020, "gone": None})
        result = migration_source._details(text)
        assert result == {"make": "Acme", "year": 2020}

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("[1]", id="not_json"),
            pytest.param('{"a": null, "a": 1}', id="repeated_key_null_first"),
            pytest.param('{"a": 1, "a": null}', id="repeated_key_null_second"),
            pytest.param('{"a": NaN}', id="nan"),
            pytest.param('{"a": {"b": 1}}', id="nested_object"),
            pytest.param('{"a": [1]}', id="array"),
        ],
    )
    def test_refusals(self, text):
        """Each invalid input raises MigrationError with message
        'bad details' and __cause__ None.
        """
        with pytest.raises(
            migration_source.migrate.MigrationError, match="bad details"
        ) as exc_info:
            migration_source._details(text)
        assert exc_info.value.__cause__ is None

    def test_refusal_not_json(self):
        """A string that is not valid JSON raises MigrationError."""
        with pytest.raises(
            migration_source.migrate.MigrationError, match="bad details"
        ) as exc_info:
            migration_source._details("not json")
        assert exc_info.value.__cause__ is None

    def test_refusal_deep_nesting(self):
        """Very deep nesting raises MigrationError, not RecursionError."""
        text = '{"a":' + "[" * 200000
        with pytest.raises(
            migration_source.migrate.MigrationError, match="bad details"
        ) as exc_info:
            migration_source._details(text)
        assert exc_info.value.__cause__ is None

    def test_refusal_surrogate_escape(self):
        """A surrogate escape like \ud800 raises MigrationError."""
        text = '{"a": "\ud800"}'
        with pytest.raises(
            migration_source.migrate.MigrationError, match="bad details"
        ) as exc_info:
            migration_source._details(text)
        assert exc_info.value.__cause__ is None


class TestRows:
    """Tests for _rows helper."""

    def test_empty_store(self, conn):
        """An empty store gives []."""
        result = migration_source._rows(conn)
        assert result == []
        assert conn.in_transaction is False

    def test_two_assets_two_cases(self, conn):
        """Two assets and two cases inserted in the wrong order come back by table, then id."""
        _insert_principal(conn)
        # Insert in wrong order
        _insert_asset(conn, "b", '{"wheels": 4}')
        _insert_case(conn, "z")
        _insert_asset(conn, "a", '{"wheels": 2}')
        _insert_case(conn, "a")

        result = migration_source._rows(conn)
        assert conn.in_transaction is False

        # Should be sorted by table name, then by id
        tables = [row[0] for row in result]
        assert tables == ["assets", "assets", "cases", "cases"]

        # Check the whole list of (table, id) pairs in order
        expected_ids = [
            ("assets", "a"),
            ("assets", "b"),
            ("cases", "a"),
            ("cases", "z"),
        ]
        actual_ids = [(r[0], r[1]["id"]) for r in result]
        assert actual_ids == expected_ids

    def test_transaction_handling_no_begin(self, conn):
        """Before the call no transaction: conn.in_transaction is False after it."""
        assert conn.in_transaction is False
        migration_source._rows(conn)
        assert conn.in_transaction is False

    def test_transaction_handling_begin(self, conn):
        """After conn.execute("BEGIN"): still True after it."""
        conn.execute("BEGIN")
        assert conn.in_transaction is True
        migration_source._rows(conn)
        assert conn.in_transaction is True
        # Clean up
        conn.execute("ROLLBACK")

    def test_dropped_table_raises(self, conn):
        """With a dropped table the call raises sqlite3.OperationalError and
        'in_transaction is False.
        """
        conn.execute("DROP TABLE leads")
        with pytest.raises(sqlite3.OperationalError):
            migration_source._rows(conn)
        assert conn.in_transaction is False

    def test_row_factory_preserved(self, conn):
        """With conn.row_factory = sqlite3.Row the result is the same as
        before row_factory was set, and it is still sqlite3.Row.
        """
        _insert_principal(conn)
        _insert_asset(conn, "a", '{"wheels": 4}')

        before = migration_source._rows(conn)

        conn.row_factory = sqlite3.Row

        after = migration_source._rows(conn)

        assert after == before
        assert conn.row_factory is sqlite3.Row
