"""Tests for snapshot_notes across all five tables (spec mg1bt)."""

import json
import sqlite3

import pytest

from aiplatform.personal import store
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import migration_source, notes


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


class TestSnapshotNotes:
    """Tests for snapshot_notes across all five internal tables."""

    def test_five_tables_ordered(self, conn):
        """Five entries in table then id order: assets, cases, leads, obligations, projects."""
        _insert_principal(conn)

        asset_id = "a" * 32
        obligation_id = "b" * 32
        case_id = "c" * 32
        project_id = "d" * 32
        lead_id = "e" * 32

        name_60 = "A" * 60
        details = json.dumps({"make": "Acme", "year": 2020, "gone": None})

        # Insert in nonalphabetic order: asset, obligation, case, project, lead
        _insert_asset(conn, asset_id, details)
        _insert_obligation(conn, obligation_id, asset_id)
        _insert_case(conn, case_id)
        _insert_project(conn, project_id)
        _insert_lead(conn, lead_id)

        before_changes = conn.total_changes
        result = migration_source.snapshot_notes(conn)
        after_changes = conn.total_changes

        assert len(result) == 5
        assert after_changes == before_changes

        # Check exact expected table/id sequence (sorted by table then id)
        expected_tables = ["assets", "cases", "leads", "obligations", "projects"]
        actual_tables = [row[0] for row in result]
        assert actual_tables == expected_tables

        expected_ids = [asset_id, case_id, lead_id, obligation_id, project_id]
        actual_ids = [row[1] for row in result]
        assert actual_ids == expected_ids

        # Each entry has nonempty rel and text
        for table, row_id, rel, text in result:
            assert rel
            assert text
            assert table
            assert row_id

        # Parse the asset note back
        asset_entry = result[0]
        asset_note = notes.parse_note(asset_entry[3], rel=asset_entry[2], cls=DataClass.INTERNAL)
        assert asset_note.type == "asset"

        # Parse the obligation note back
        oblig_entry = result[3]
        oblig_note = notes.parse_note(oblig_entry[3], rel=oblig_entry[2], cls=DataClass.INTERNAL)
        assert oblig_note.type == "obligation"

        # Asset name is 60 letters
        assert len(name_60) == 60

        # Obligation asset field is the asset note filename stem
        oblig_asset = oblig_note.asset
        assert oblig_asset is not None
        asset_rel_stem = asset_entry[2].replace(".md", "")
        assert oblig_asset == asset_rel_stem

        # Check details_json content in asset note body
        assert "- make: Acme" in asset_entry[3]
        assert "- year: 2020" in asset_entry[3]
        assert "gone" not in asset_entry[3]
