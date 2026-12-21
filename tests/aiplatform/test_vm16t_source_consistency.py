"""Tests for snapshot_notes read boundary: consistent view across tables."""

import contextlib
import sqlite3


def test_snapshot_notes_consistency():
    """Verify snapshot_notes returns ordered rows and preserves caller transaction."""
    from aiplatform.vault.migration_source import snapshot_notes

    from aiplatform.personal import store

    conn = sqlite3.connect(":memory:")
    with contextlib.closing(conn):
        store.migrate(conn)
        conn.execute("INSERT INTO principals VALUES ('p1','Self','self',NULL)")
        conn.execute(
            "INSERT INTO cases VALUES ('r1','admin','p1','Admin Case','open',"
            "NULL,'action','owner','owner','{}','t1','2024-01-01T00:00:00Z',"
            "'2024-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO projects VALUES ('r1','business','p1','Proj One',NULL,"
            "'open',NULL,'2024-01-01T00:00:00Z','2024-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO leads VALUES ('r1','business','p1','Lead One',NULL,"
            "'open','Lead notes text','2024-01-01T00:00:00Z','2024-01-01T00:00:00Z')"
        )
        conn.commit()
        conn.execute("BEGIN")
        conn.execute(
            "INSERT INTO cases VALUES ('r2','business','p1','Case Two','open',"
            "NULL,'action','owner','owner','{}','t2','2024-02-01T00:00:00Z',"
            "'2024-02-01T00:00:00Z')"
        )
        rows = snapshot_notes(conn)
        assert len(rows) == 4
        assert rows[0][0] == "cases" and rows[0][1] == "r1"
        assert rows[1][0] == "cases" and rows[1][1] == "r2"
        assert rows[2][0] == "leads" and rows[2][1] == "r1"
        assert rows[3][0] == "projects" and rows[3][1] == "r1"
        assert conn.in_transaction
        conn.rollback()
        remaining = conn.execute(
            "SELECT COUNT(*) FROM cases UNION ALL SELECT COUNT(*) FROM leads "
            "UNION ALL SELECT COUNT(*) FROM projects"
        ).fetchall()
        assert sum(r[0] for r in remaining) == 3
        for row in rows:
            assert "source" not in str(row)
            assert "principal" not in str(row)
            assert row[3] is None or "None" not in str(row[3])
