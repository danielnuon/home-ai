"""Offline purge coverage: schema FK assertions and purge-delete-survey tests."""

import sqlite3
from datetime import UTC, datetime

from aiplatform.pipeline_engine.chat_shelf import ChatShelf
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.task_store.schema import MIGRATIONS


def _clock_factory() -> tuple[datetime, callable]:
    """Return a clock value and a setter."""
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)

    def get() -> datetime:
        return now

    def set_dt(dt: datetime) -> None:
        nonlocal now
        now = dt

    return get, set_dt


def _make_store(clock_get: callable) -> WorkStore:
    """Build a WorkStore with all schema tables present."""
    conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    for version, script in enumerate(MIGRATIONS, start=1):
        conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {version};\nCOMMIT;")
    from aiplatform.pipeline_engine.chat_shelf import SCHEMA as SHELF_SCHEMA
    from aiplatform.pipeline_engine.later import SCHEMA as LATER_SCHEMA

    conn.executescript(SHELF_SCHEMA)
    conn.executescript(LATER_SCHEMA)
    return WorkStore(conn, clock_get)


def _fk_rows_for_target(conn: sqlite3.Connection, target: str) -> list[tuple]:
    """Return all FK rows where the referenced table matches *target*."""
    all_tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
    ]
    rows: list[tuple] = []
    for tbl in all_tables:
        for fk in conn.execute(f"PRAGMA foreign_key_list({tbl})").fetchall():
            if fk[2] == target:
                rows.append((tbl, fk[3], fk[4]))
    return rows


# ── Hardcoded FK assertions ────────────────────────────────────────────────

# Discovered from the live schema.  Freeze as literals so future tables
# that reference threads / turns / sessions cause this test to fail with a
# useful message until the reviewer adds them to the set below.

_THRDS_FK: list[tuple[str, str, str]] = [
    ("chat_shelf", "thread_id", "id"),
    ("later_messages", "thread_id", "id"),
    ("ideas", "thread_id", "id"),
    ("routes", "thread_id", "id"),
    ("sessions", "thread_id", "id"),
    ("tasks", "thread_id", "id"),
    ("thread_events", "thread_id", "id"),
    ("thread_summaries", "thread_id", "id"),
    ("threads", "parent_thread", "id"),
    ("turns", "thread_id", "id"),
]

_TURNS_FK: list[tuple[str, str, str]] = [
    ("thread_summaries", "upto_turn", "id"),
    ("turns", "parent_id", "id"),
]

_SESSIONS_FK: list[tuple[str, str, str]] = [
    ("thread_events", "session_id", "id"),
    ("turns", "session_id", "id"),
]


class TestSchemaForeignKeys:
    """Assert every FK targeting threads, turns or sessions."""

    def test_fk_threads(self) -> None:
        """All FKs targeting threads are accounted for."""
        clock_get, _ = _clock_factory()
        store = _make_store(clock_get)
        actual = _fk_rows_for_target(store.conn, "threads")
        mapped = sorted((t, rc, refc) for t, rc, refc in actual)
        expected = sorted(_THRDS_FK)
        assert mapped == expected, (
            f"FKs targeting threads mismatch.\n  present: {mapped}\n  expected: {expected}"
        )

    def test_fk_turns(self) -> None:
        """All FKs targeting turns are accounted for."""
        clock_get, _ = _clock_factory()
        store = _make_store(clock_get)
        actual = _fk_rows_for_target(store.conn, "turns")
        mapped = sorted((t, rc, refc) for t, rc, refc in actual)
        expected = sorted(_TURNS_FK)
        assert mapped == expected, (
            f"FKs targeting turns mismatch.\n  present: {mapped}\n  expected: {expected}"
        )

    def test_fk_sessions(self) -> None:
        """All FKs targeting sessions are accounted for."""
        clock_get, _ = _clock_factory()
        store = _make_store(clock_get)
        actual = _fk_rows_for_target(store.conn, "sessions")
        mapped = sorted((t, rc, refc) for t, rc, refc in actual)
        expected = sorted(_SESSIONS_FK)
        assert mapped == expected, (
            f"FKs targeting sessions mismatch.\n  present: {mapped}\n  expected: {expected}"
        )

    def test_fk_sets_nonempty(self) -> None:
        """At least one FK exists for each target table."""
        assert _THRDS_FK, "threads FK set must be nonempty"
        assert _TURNS_FK, "turns FK set must be nonempty"
        assert _SESSIONS_FK, "sessions FK set must be nonempty"


class TestPurgeDelete:
    """Delete one conversation, purge it, verify the survivor."""

    def _insert_data(self, store: WorkStore, tid: str, counter: int) -> None:
        """Insert synthetic data referencing *tid* across FK tables."""
        conn = store.conn
        suffix = f"{counter:04x}"
        # session
        conn.execute(
            "INSERT INTO sessions (id, thread_id, kind, employee, state, "
            "started, ended, end_reason) "
            "VALUES (?, ?, 'lead', 'alice', 'ended', ?, ?, ?)",
            (f"SESS_{suffix}", tid, store.now(), store.now(), "completed"),
        )
        # turn
        conn.execute(
            "INSERT INTO turns (id, thread_id, session_id, author, front_end, "
            "detail_level, text, time) "
            "VALUES (?, ?, ?, 'owner', 'web', 'full', 'hello', ?)",
            (f"TURN_{suffix}", tid, f"SESS_{suffix}", store.now()),
        )
        # thread_summary
        conn.execute(
            "INSERT INTO thread_summaries (thread_id, detail_level, text, upto_turn, time) "
            "VALUES (?, 'full', 'summary', ?, ?)",
            (tid, f"TURN_{suffix}", store.now()),
        )
        # later message
        conn.execute(
            "INSERT INTO later_messages (id, thread_id, text, created) VALUES (?, ?, 'saved', ?)",
            (f"LAT_{suffix}", tid, store.now()),
        )

    def test_delete_and_purge_one_of_two(self) -> None:
        """Delete one conversation, purge it; the other survives."""
        clock_get, clock_set = _clock_factory()
        store = _make_store(clock_get)
        shelf = ChatShelf(store, lambda _: False, lambda _: None)

        # Two conversations
        tid1 = store.open_thread("atlas", "Chat One")
        tid2 = store.open_thread("atlas", "Chat Two")

        # Insert data for both
        self._insert_data(store, tid1, 0)
        self._insert_data(store, tid2, 1)

        # Pin both so they exist in chat_shelf
        shelf.pin(tid1, True)
        shelf.pin(tid2, True)

        # Delete only tid1
        shelf.delete(tid1)

        # Advance clock past KEEP_DAYS so tid1 is due
        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))

        # Purge tid1
        shelf.purge(tid1)

        # tid2 must still exist
        assert store.thread(tid2) is not None, "tid2 should survive purge"

        # tid1's data must be gone
        assert (
            store.conn.execute(
                "SELECT count(*) FROM turns WHERE thread_id = ?", (tid1,)
            ).fetchone()[0]
            == 0
        ), "turns for tid1 should be gone"
        assert (
            store.conn.execute(
                "SELECT count(*) FROM sessions WHERE thread_id = ?", (tid1,)
            ).fetchone()[0]
            == 0
        ), "sessions for tid1 should be gone"
        assert (
            store.conn.execute(
                "SELECT count(*) FROM thread_summaries WHERE thread_id = ?", (tid1,)
            ).fetchone()[0]
            == 0
        ), "thread_summaries for tid1 should be gone"

        # Foreign keys must be clean
        result = store.conn.execute("PRAGMA foreign_key_check").fetchall()
        assert result == [], f"foreign_key_check found violations: {result}"
