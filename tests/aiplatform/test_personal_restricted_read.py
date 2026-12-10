"""`restricted.read_restricted`: the read-only opening for readers running as another user."""

import os
import sqlite3
from pathlib import Path

import pytest

from aiplatform.personal.restricted import (
    Caller,
    RestrictedAccessError,
    open_restricted,
    read_restricted,
)
from aiplatform.personal.store import WrongStoreError, migrate

OWNER = Caller("brain", owner_command=True, stepped_up=True)


def _made(tmp_path: Path) -> Path:
    path = tmp_path / "personal-restricted.db"
    open_restricted(Caller("tools", restricted_scope=True), path).close()
    return path


def test_absent_file_is_none_and_not_created(tmp_path: Path) -> None:
    """Absent file is none and not created."""
    path = tmp_path / "personal-restricted.db"
    assert read_restricted(OWNER, path) is None
    assert not path.exists()


def test_reads_but_cannot_write(tmp_path: Path) -> None:
    """Reads but cannot write."""
    conn = read_restricted(OWNER, _made(tmp_path))
    assert conn is not None
    assert conn.execute("SELECT count(*) FROM principals").fetchone()[0] == 0
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship) VALUES ('x','X','self')"
        )


def test_step_up_fails_closed_by_default(tmp_path: Path) -> None:
    """Step up fails closed by default."""
    path = _made(tmp_path)
    with pytest.raises(RestrictedAccessError):
        read_restricted(Caller("brain", owner_command=True), path)
    assert read_restricted(Caller("brain", owner_command=True), path, stepup_restricted_views=False)


def test_refuses_caller_without_scope(tmp_path: Path) -> None:
    """Refuses caller without scope."""
    with pytest.raises(RestrictedAccessError):
        read_restricted(Caller("someone", stepped_up=True), _made(tmp_path))


def test_refuses_open_mode(tmp_path: Path) -> None:
    """Refuses open mode."""
    path = _made(tmp_path)
    os.chmod(path, 0o640)
    with pytest.raises(RestrictedAccessError):
        read_restricted(OWNER, path)


def test_refuses_internal_store(tmp_path: Path) -> None:
    """Refuses internal store."""
    path = tmp_path / "personal.db"
    conn = sqlite3.connect(path, isolation_level=None)
    migrate(conn)
    conn.close()
    os.chmod(path, 0o600)
    with pytest.raises(WrongStoreError):
        read_restricted(OWNER, path)


def test_refuses_old_migration(tmp_path: Path) -> None:
    """Refuses old migration."""
    path = _made(tmp_path)
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA user_version = 2")
    conn.close()
    with pytest.raises(WrongStoreError, match="version 2"):
        read_restricted(OWNER, path)


def test_memory_refuses_every_restricted_store_domain() -> None:
    """Memory's refused domains cover every domain the restricted store holds."""
    from aiplatform.personal import memory, restricted

    assert restricted.RESTRICTED_DOMAINS <= memory.RESTRICTED_DOMAINS
