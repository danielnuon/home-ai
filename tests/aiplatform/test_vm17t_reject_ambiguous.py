"""Reject lossy asset data and invalid domains in the dry run."""

import contextlib
import sqlite3

import pytest


@pytest.mark.parametrize(
    "details_json",
    [
        '{"zz-sentinel-17":',
        "[1, 2, 3]",
        '{"a": 1, "a": 2}',
        '{"val": NaN}',
    ],
)
def test_malformed_details_json(details_json: str) -> None:
    """Malformed details_json raises MigrationError without leaking id or JSON."""
    from aiplatform.vault.migration_source import snapshot_notes

    from aiplatform.personal import store
    from aiplatform.vault.migrate import MigrationError

    with contextlib.closing(sqlite3.connect(":memory:")) as conn:
        store.migrate(conn)
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship, color) VALUES (?, ?, ?, ?)",
            ("zz-sentinel-17", "Self", "self", None),
        )
        conn.execute(
            "INSERT INTO assets (id, domain, principal, kind, name, details_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                "zz-sentinel-17",
                "home",
                "zz-sentinel-17",
                "appliance",
                "Test Appliance",
                details_json,
            ),
        )
        with pytest.raises(MigrationError) as exc_info:
            snapshot_notes(conn)
        msg = str(exc_info.value)
        assert "zz-sentinel-17" not in msg
        assert details_json not in msg


@pytest.mark.parametrize("domain", ["finances", "synthetic-secret"])
def test_invalid_domain(domain: str) -> None:
    """Invalid domain raises MigrationError without leaking id or domain."""
    from aiplatform.vault.migration_source import snapshot_notes

    from aiplatform.personal import store
    from aiplatform.vault.migrate import MigrationError

    with contextlib.closing(sqlite3.connect(":memory:")) as conn:
        store.migrate(conn)
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship, color) VALUES (?, ?, ?, ?)",
            ("zz-sentinel-17", "Self", "self", None),
        )
        conn.execute(
            "INSERT INTO assets (id, domain, principal, kind, name, details_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("zz-sentinel-17", domain, "zz-sentinel-17", "appliance", "Test Appliance", "{}"),
        )
        with pytest.raises(MigrationError) as exc_info:
            snapshot_notes(conn)
        msg = str(exc_info.value)
        assert "zz-sentinel-17" not in msg
        assert domain not in msg
