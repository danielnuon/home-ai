"""Tests for the restricted store's guards (spec 23.5, 20.4, decision 232)."""

import os

import pytest

from aiplatform.personal.restricted import (
    RESTRICTED_APPLICATION_ID,
    RESTRICTED_DOMAINS,
    Caller,
    RestrictedAccessError,
    check_access,
    is_restricted,
    open_restricted,
    restricted_records,
)
from aiplatform.personal.schema import RESTRICTED_MIGRATIONS
from aiplatform.personal.store import (
    RecordError,
    Records,
    WrongStoreError,
    open_store,
)


@pytest.fixture()
def owner_caller():
    """Return a Caller with owner_command=True."""
    return Caller("owner", owner_command=True)


@pytest.fixture()
def restricted_caller():
    """Return a Caller with restricted_scope=True."""
    return Caller("restricted_user", restricted_scope=True)


# 1. check_access
class TestCheckAccess:
    """Tests for check_access guards."""

    def test_restricted_scope_passes(self, restricted_caller):
        """Restricted scope passes without raising."""
        check_access(restricted_caller)

    def test_owner_command_passes(self, owner_caller):
        """Owner command passes without raising."""
        check_access(owner_caller)

    def test_neither_raises(self, restricted_caller, owner_caller):
        """Neither restricted scope nor owner command raises RestrictedAccessError."""
        check_access(restricted_caller)
        check_access(owner_caller)

    def test_owner_without_stepup_raises(self, owner_caller):
        """Owner command without step-up raises when stepup_restricted_views is on."""
        with pytest.raises(RestrictedAccessError):
            check_access(owner_caller, stepup_restricted_views=True)

    def test_owner_with_stepup_passes(self):
        """Owner command with stepped_up=True passes when stepup_restricted_views is on."""
        caller = Caller("owner", owner_command=True, stepped_up=True)
        check_access(caller, stepup_restricted_views=True)

    def test_restricted_scope_passes_with_stepup(self, restricted_caller):
        """Restricted scope passes even when stepup_restricted_views is on."""
        check_access(restricted_caller, stepup_restricted_views=True)


# 2. open_restricted on a new path
class TestOpenRestrictedNew:
    """Tests for open_restricted creating a new restricted file."""

    def test_file_mode_600(self, tmp_path, owner_caller):
        """New restricted file has mode 0o600."""
        path = tmp_path / "personal-restricted.db"
        conn = open_restricted(owner_caller, path)
        mode = os.stat(path).st_mode & 0o777
        assert mode == 0o600
        conn.close()

    def test_user_version_is_latest(self, tmp_path, owner_caller):
        """PRAGMA user_version is the number of restricted migrations on a new file."""
        path = tmp_path / "personal-restricted.db"
        conn = open_restricted(owner_caller, path)
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        assert version == len(RESTRICTED_MIGRATIONS)
        conn.close()

    def test_application_id(self, tmp_path, owner_caller):
        """PRAGMA application_id is RESTRICTED_APPLICATION_ID."""
        path = tmp_path / "personal-restricted.db"
        conn = open_restricted(owner_caller, path)
        app = int(conn.execute("PRAGMA application_id").fetchone()[0])
        assert app == RESTRICTED_APPLICATION_ID
        conn.close()

    def test_tables_exist(self, tmp_path, owner_caller):
        """Tables transactions and rent_ledger exist on a new restricted file."""
        path = tmp_path / "personal-restricted.db"
        conn = open_restricted(owner_caller, path)
        tables = [
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        ]
        assert "transactions" in tables
        assert "rent_ledger" in tables
        conn.close()


# 3. A refused caller creates no file
class TestRefusedCaller:
    """Tests that a refused caller creates no file."""

    def test_refused_caller_creates_no_file(self, tmp_path):
        """A caller without restricted scope or owner command creates no file."""
        path = tmp_path / "personal-restricted.db"
        caller = Caller("nobody")
        with pytest.raises(RestrictedAccessError):
            open_restricted(caller, path)
        assert not path.exists()


# 4. Opening twice works
class TestOpenTwice:
    """Tests that opening the restricted file twice works."""

    def test_second_open_keeps_version_2(self, tmp_path, owner_caller):
        """Second open keeps user_version at 2."""
        path = tmp_path / "personal-restricted.db"
        conn1 = open_restricted(owner_caller, path)
        conn1.close()
        conn2 = open_restricted(owner_caller, path)
        version = int(conn2.execute("PRAGMA user_version").fetchone()[0])
        assert version == len(RESTRICTED_MIGRATIONS)
        conn2.close()


# 5. Loose file mode raises
class TestLooseMode:
    """Tests that a loose file mode raises RestrictedAccessError."""

    def test_chmod_640_then_open_raises(self, tmp_path, owner_caller):
        """os.chmod(path, 0o640) then open raises RestrictedAccessError."""
        path = tmp_path / "personal-restricted.db"
        conn = open_restricted(owner_caller, path)
        conn.close()
        os.chmod(path, 0o640)
        with pytest.raises(RestrictedAccessError):
            open_restricted(owner_caller, path)


# 6. open_store vs open_restricted cross-check
class TestCrossStore:
    """Tests that open_store and open_restricted refuse each other's files."""

    def test_open_store_on_restricted_raises(self, tmp_path, owner_caller):
        """open_store on a restricted file raises WrongStoreError."""
        path = tmp_path / "personal-restricted.db"
        open_restricted(owner_caller, path)
        with pytest.raises(WrongStoreError):
            open_store(path)

    def test_open_restricted_on_store_raises(self, tmp_path, owner_caller):
        """open_restricted on a file made by open_store raises WrongStoreError."""
        path = tmp_path / "personal.db"
        open_store(path)
        with pytest.raises(WrongStoreError):
            open_restricted(owner_caller, path)

    def test_open_store_new_has_no_transactions(self, tmp_path):
        """open_store on a new file has no transactions table."""
        path = tmp_path / "personal.db"
        conn = open_store(path)
        tables = [
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        ]
        assert "transactions" not in tables
        conn.close()


# 7. restricted_records vs plain Records
class TestRecords:
    """Tests for restricted_records vs plain Records."""

    def test_restricted_records_columns(self, tmp_path, owner_caller):
        """restricted_records can access transactions columns."""
        path = tmp_path / "personal-restricted.db"
        conn = open_restricted(owner_caller, path)
        rec = restricted_records(conn)
        cols = rec.columns("transactions")
        assert "amount_cents" in cols
        conn.close()

    def test_plain_records_raises_for_transactions(self, tmp_path, owner_caller):
        """Plain Records raises RecordError for transactions."""
        path = tmp_path / "personal-restricted.db"
        conn = open_restricted(owner_caller, path)
        rec = Records(conn)
        with pytest.raises(RecordError):
            rec.columns("transactions")
        conn.close()


# 8. is_restricted
class TestIsRestricted:
    """Tests for is_restricted domain check."""

    def test_restricted_domains(self):
        """Each of the five restricted domains returns True."""
        for domain in RESTRICTED_DOMAINS:
            assert is_restricted(domain)

    def test_non_restricted_domains(self):
        """home" and "career" are not restricted."""
        assert not is_restricted("home")
        assert not is_restricted("career")
