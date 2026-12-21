"""Tests for snapshot_notes read boundary on asset details (spec v2 section 7.4)."""

import sqlite3
from contextlib import closing

from aiplatform.personal.store import migrate


def _setup(conn: sqlite3.Connection) -> None:
    """Insert a self principal, one home asset, and one home obligation."""
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES (?, ?, ?)",
        ("p1", "Me", "self"),
    )
    conn.execute(
        "INSERT INTO assets (id, domain, principal, kind, name, details_json, odometer) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("a1", "home", "p1", "appliance", "Pump", '{"label":"oak","size":12}', 0),
    )
    conn.execute(
        "INSERT INTO obligations (id, domain, principal, title, rule, asset_id) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("o1", "home", "p1", "Pump maintenance", "monthly", "a1"),
    )
    conn.commit()


def _check_results(results: list[tuple[str, str, str, str]]) -> None:
    """Assert the two sorted entries have expected content."""
    assert len(results) == 2
    results.sort(key=lambda r: r[0] + "/" + r[1])
    asset_row, oblig_row = results
    assert asset_row[0] == "assets" and asset_row[1] == "a1"
    text = asset_row[3]
    assert "- label: oak" in text and "- size: 12" in text and "- odometer: 0" in text
    assert oblig_row[0] == "obligations" and oblig_row[1] == "o1"
    assert "asset: pump-a1" in oblig_row[3] and "repeat: monthly" in oblig_row[3]


def test_snapshot_notes_asset_and_obligation() -> None:
    """snapshot_notes returns sorted (table, row_id, rel, full_text) for assets and obligations."""
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        migrate(conn)
        _setup(conn)
        before_changes = conn.total_changes
        before_version = conn.execute("PRAGMA user_version").fetchone()[0]
        before_details = conn.execute("SELECT details_json FROM assets WHERE id='a1'").fetchone()[0]
        from aiplatform.vault.migration_source import snapshot_notes

        results = snapshot_notes(conn)
    _check_results(results)
    assert conn.total_changes == before_changes
    assert conn.execute("PRAGMA user_version").fetchone()[0] == before_version
    assert (
        conn.execute("SELECT details_json FROM assets WHERE id='a1'").fetchone()[0]
        == before_details
    )
    assert conn.execute("SELECT * FROM assets WHERE id='a1'").fetchone() is not None


def test_snapshot_notes_with_row_factory() -> None:
    """snapshot_notes works when the connection uses sqlite3.Row as row_factory."""
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        migrate(conn)
        _setup(conn)
        before_changes = conn.total_changes
        before_version = conn.execute("PRAGMA user_version").fetchone()[0]
        before_details = conn.execute("SELECT details_json FROM assets WHERE id='a1'").fetchone()[0]
        from aiplatform.vault.migration_source import snapshot_notes

        results = snapshot_notes(conn)
    _check_results(results)
    assert conn.total_changes == before_changes
    assert conn.execute("PRAGMA user_version").fetchone()[0] == before_version
    assert (
        conn.execute("SELECT details_json FROM assets WHERE id='a1'").fetchone()[0]
        == before_details
    )
    assert conn.execute("SELECT * FROM assets WHERE id='a1'").fetchone() is not None
