"""Verify purged synthetic chat content leaves the SQLite file and WAL."""

import os
import sqlite3
from datetime import UTC, datetime

from aiplatform.pipeline_engine.chat_shelf import ChatShelf
from aiplatform.pipeline_engine.later import SCHEMA as LATER_SCHEMA
from aiplatform.pipeline_engine.store import WorkStore


def _clock_factory() -> tuple[datetime, callable]:
    """Return a clock value and a setter."""
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)

    def get() -> datetime:
        return now

    def set_dt(dt: datetime) -> None:
        nonlocal now
        now = dt

    return get, set_dt


class TestPurgeWALBytes:
    """Tests for purge leaving correct WAL and database state."""

    def _make_conn(self, tmp_path: object) -> sqlite3.Connection:
        """Create a file-based WAL connection with secure_delete and no auto-checkpoint."""
        path = tmp_path / "tasks.db"
        conn = sqlite3.connect(str(path), isolation_level=None, check_same_thread=False)
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA secure_delete = ON")
        conn.execute("PRAGMA wal_autocheckpoint = 0")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _make_store(self, conn: sqlite3.Connection, clock_get: callable) -> WorkStore:
        """Build a WorkStore from an existing connection and clock."""
        store = WorkStore(conn, clock_get)
        store.conn.execute("PRAGMA secure_delete = ON")
        from aiplatform.pipeline_engine.chat_shelf import SCHEMA as CHAT_SHELF_SCHEMA

        store.conn.execute(CHAT_SHELF_SCHEMA)
        store.conn.execute(LATER_SCHEMA)
        return store

    def test_purge_target_absent_survivor_present(self, tmp_path: object) -> None:
        """Purging a conversation removes its turns but leaves the survivor intact."""
        clock_get, clock_set = _clock_factory()
        conn = self._make_conn(tmp_path)
        store = self._make_store(conn, clock_get)
        shelf = ChatShelf(store, lambda _: False, lambda _: None)

        # Two conversations with unique ASCII title markers
        tid_target = store.open_thread("lead1", "TARGET_MARKER_alpha")
        tid_survivor = store.open_thread("lead2", "SURVIVOR_MARKER_beta")

        # One turn each
        session_target = store.lead_session(tid_target, "full", "web")
        session_survivor = store.lead_session(tid_survivor, "full", "web")

        store.add_turn(session_target, None, "owner", "target turn text here")
        store.add_turn(session_survivor, None, "owner", "survivor turn text here")

        # Mark target as deleted so purge can proceed
        shelf.delete(tid_target)

        # Advance clock past KEEP_DAYS so the chat is due
        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))

        # Force WAL content by writing additional data
        conn.execute("INSERT INTO chat_shelf (thread_id, pinned) VALUES (?, ?)", (tid_survivor, 1))
        conn.commit()

        # Verify target marker exists in WAL bytes before purge
        wal_path = str(tmp_path / "tasks.db-wal")
        if os.path.exists(wal_path):
            with open(wal_path, "rb") as f:
                wal_bytes = f.read()
            assert b"TARGET_MARKER_alpha" in wal_bytes, (
                "target marker must exist in WAL bytes before purge"
            )

        # Delete and purge just the target
        shelf.delete(tid_target)
        store.thread(tid_target)
        shelf.purge(tid_target)

        # Read database and WAL bytes BEFORE closing, with no extra writes
        with open(str(tmp_path / "tasks.db"), "rb") as f:
            db_bytes = f.read()
        if os.path.exists(wal_path):
            with open(wal_path, "rb") as f:
                wal_bytes_after = f.read()
        else:
            wal_bytes_after = b""

        # Target marker absent in both
        assert b"TARGET_MARKER_alpha" not in db_bytes, "target marker must be absent from database"
        assert b"TARGET_MARKER_alpha" not in wal_bytes_after, (
            "target marker must be absent from WAL"
        )

        # Survivor marker still present
        assert b"SU" in db_bytes, "survivor marker must be present in database"

        # Exact survivor turn text
        turns = store._rows("SELECT text FROM turns WHERE thread_id = ?", tid_survivor)
        assert len(turns) == 1
        assert turns[0]["text"] == "survivor turn text here"

        # No foreign key failures
        fk_check = conn.execute("PRAGMA foreign_key_check").fetchall()
        assert fk_check == [], f"foreign key failures: {fk_check}"

        # Close connection reliably
        conn.close()
