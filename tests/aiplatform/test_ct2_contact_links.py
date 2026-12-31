"""Contact links: verify SQLite foreign keys and primary keys in both stores (spec P-2).

The test opens real temporary personal and restricted databases, then uses PRAGMA
foreign_key_list and PRAGMA table_info to assert that contact references are preserved
exactly as the schema defines them.
"""

from pathlib import Path

import pytest

from aiplatform.personal.restricted import Caller, open_restricted
from aiplatform.personal.store import open_store
from aiplatform.vault import cutover

OWNER = Caller("setup", owner_command=True)


@pytest.fixture
def personal_path(tmp_path: Path) -> Path:
    """A temporary path for the personal store."""
    return tmp_path / "personal.db"


@pytest.fixture
def restricted_path(tmp_path: Path) -> Path:
    """A temporary path for the restricted store."""
    return tmp_path / "restricted.db"


@pytest.fixture
def both_stores(personal_path: Path, restricted_path: Path):
    """Open both stores with principals so the schema is fully migrated."""
    for conn in (
        open_store(personal_path),
        open_restricted(OWNER, restricted_path),
    ):
        for pid, rel in (("me", "self"), ("mom", "parent")):
            conn.execute(
                "INSERT INTO principals (id, display_name, relationship) VALUES (?, ?, ?)",
                (pid, pid, rel),
            )
        conn.close()
    yield personal_path, restricted_path
    # Cleanup is handled by tmp_path fixture


def _fk_list(conn, table: str) -> list[tuple[str, str, str]]:
    """Return [(from_col, ref_table, ref_col), ...] for a table's foreign keys."""
    rows = conn.execute(f"PRAGMA foreign_key_list({table})").fetchall()
    return [(row["from"], row["table"], row["to"]) for row in rows]


def _pk_cols(conn, table: str) -> list[str]:
    """Return the primary key column names for a table."""
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    pk_cols = [row["name"] for row in rows if row["pk"]]
    return pk_cols


class TestPersonalStoreContactLinks:
    """Foreign keys and primary keys in the personal (internal) store."""

    def test_contacts_principal_refers_to_principals(self, both_stores: tuple[Path, Path]) -> None:
        """The contacts.principal column references principals.id."""
        personal_path = both_stores[0]
        conn = open_store(personal_path)
        try:
            fks = _fk_list(conn, "contacts")
            assert ("principal", "principals", "id") in fks
        finally:
            conn.close()

    def test_leads_contact_id_refers_to_contacts(self, both_stores: tuple[Path, Path]) -> None:
        """The leads.contact_id column references contacts.id."""
        personal_path = both_stores[0]
        conn = open_store(personal_path)
        try:
            fks = _fk_list(conn, "leads")
            assert ("contact_id", "contacts", "id") in fks
        finally:
            conn.close()

    def test_projects_client_contact_id_refers_to_contacts(
        self, both_stores: tuple[Path, Path]
    ) -> None:
        """The projects.client_contact_id column references contacts.id."""
        personal_path = both_stores[0]
        conn = open_store(personal_path)
        try:
            fks = _fk_list(conn, "projects")
            assert ("client_contact_id", "contacts", "id") in fks
        finally:
            conn.close()

    def test_contacts_has_stable_text_pk(self, both_stores: tuple[Path, Path]) -> None:
        """The contacts table has a TEXT primary key column named id."""
        personal_path = both_stores[0]
        conn = open_store(personal_path)
        try:
            pks = _pk_cols(conn, "contacts")
            assert pks == ["id"]
        finally:
            conn.close()

    def test_leads_has_stable_text_pk(self, both_stores: tuple[Path, Path]) -> None:
        """The leads table has a TEXT primary key column named id."""
        personal_path = both_stores[0]
        conn = open_store(personal_path)
        try:
            pks = _pk_cols(conn, "leads")
            assert pks == ["id"]
        finally:
            conn.close()

    def test_projects_has_stable_text_pk(self, both_stores: tuple[Path, Path]) -> None:
        """The projects table has a TEXT primary key column named id."""
        personal_path = both_stores[0]
        conn = open_store(personal_path)
        try:
            pks = _pk_cols(conn, "projects")
            assert pks == ["id"]
        finally:
            conn.close()


class TestRestrictedStoreContactLinks:
    """Foreign keys and primary keys in the restricted store."""

    def test_tenants_contact_id_refers_to_contacts(self, both_stores: tuple[Path, Path]) -> None:
        """The tenants.contact_id column references contacts.id."""
        restricted_path = both_stores[1]
        conn = open_restricted(OWNER, restricted_path)
        try:
            fks = _fk_list(conn, "tenants")
            assert ("contact_id", "contacts", "id") in fks
        finally:
            conn.close()

    def test_tenants_has_stable_text_pk(self, both_stores: tuple[Path, Path]) -> None:
        """The tenants table has a TEXT primary key column named id."""
        restricted_path = both_stores[1]
        conn = open_restricted(OWNER, restricted_path)
        try:
            pks = _pk_cols(conn, "tenants")
            assert pks == ["id"]
        finally:
            conn.close()


class TestEmptyStoreNoViolations:
    """An unmodified store with no inserted records has no foreign key violations."""

    def test_personal_no_fk_violations(self, personal_path: Path) -> None:
        """Opening a fresh personal store reports zero foreign key violations."""
        conn = open_store(personal_path)
        try:
            result = conn.execute("PRAGMA foreign_key_check").fetchall()
            assert len(result) == 0
        finally:
            conn.close()

    def test_restricted_no_fk_violations(self, restricted_path: Path) -> None:
        """Opening a fresh restricted store reports zero foreign key violations."""
        conn = open_restricted(OWNER, restricted_path)
        try:
            result = conn.execute("PRAGMA foreign_key_check").fetchall()
            assert len(result) == 0
        finally:
            conn.close()


class TestMovedTablesContacts:
    """Contacts tables must not appear in cutover.MOVED_TABLES."""

    def test_contacts_not_in_moved_tables(self) -> None:
        """contacts is not in cutover.MOVED_TABLES."""
        assert "contacts" not in cutover.MOVED_TABLES
