"""Test post-cutover run_daily closes both readers when vault raises (spec bv5lt).

When the cutover marker exists, run_daily opens two SQLite connections: the
main ``personal.db`` via ``open_read_only`` and an in-memory copy via
``vault_source.principals_only``.  If the injected vault callback raises,
both connections must be closed before the exception propagates, and no brief
is published.
"""

import contextlib
import sqlite3
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from aiplatform.personal.brief_job import open_read_only, run_daily
from aiplatform.personal.store import Records, migrate
from aiplatform.personal.vault_source import principals_only


def _setup_db(db: Path) -> None:
    """Create ``db`` with a self principal and one case due 2026-12-05."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    migrate(conn)
    records = Records(conn)
    records.insert(
        "principals",
        {"id": "me", "display_name": "Me", "relationship": "self"},
        actor="t",
    )
    records.insert(
        "cases",
        {
            "domain": "legal",
            "principal": "me",
            "status": "open",
            "title": "File the form",
            "due": "2026-12-05T00:00:00Z",
            "source": "owner",
            "created": "2026-11-01T00:00:00Z",
            "updated": "2026-11-01T00:00:00Z",
        },
        actor="t",
    )
    conn.commit()
    conn.close()


def test_post_cutover_vault_raises_both_readers_closed(tmp_path: Path) -> None:
    """Post-cutover with a vault callback that raises: both readers closed."""
    db = tmp_path / "personal.db"
    folder = tmp_path / "briefs"
    marker = tmp_path / "vault-cutover.json"

    _setup_db(db)
    marker.touch()

    conn_read_only = None
    conn_principals = None
    vault_call_count = 0

    def wrapper_open_read_only(path: Path) -> Records:
        nonlocal conn_read_only
        rec = open_read_only(path)
        conn_read_only = rec.conn
        return rec

    def wrapper_principals_only(records: Records) -> Records:
        nonlocal conn_principals
        rec = principals_only(records)
        conn_principals = rec.conn
        return rec

    def vault_callback() -> None:
        nonlocal vault_call_count
        vault_call_count += 1
        raise OSError("vault unavailable")

    import aiplatform.personal.brief_job as bj
    import aiplatform.personal.vault_source as vs

    with (
        patch.object(bj, "open_read_only", wrapper_open_read_only),
        patch.object(vs, "principals_only", wrapper_principals_only),
        contextlib.suppress(OSError),
    ):
        run_daily(
            datetime(2026, 12, 5, 6, 15).date(),
            db=db,
            folder=folder,
            sources=None,
            vault=vault_callback,
        )

    # Vault was called exactly once (raised, no retry)
    assert vault_call_count == 1

    # No brief is published
    assert not (folder / "daily-2026-12-05.json").exists()

    # Both captured connections are closed: SELECT 1 raises ProgrammingError
    assert conn_read_only is not None
    assert conn_principals is not None

    try:
        conn_read_only.execute("SELECT 1")
        raise AssertionError("open_read_only connection should be closed")
    except sqlite3.ProgrammingError:
        pass

    try:
        conn_principals.execute("SELECT 1")
        raise AssertionError("principals_only connection should be closed")
    except sqlite3.ProgrammingError:
        pass
