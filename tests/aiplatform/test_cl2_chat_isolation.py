"""Tests for purging a complete chat without changing another chat."""

import sqlite3
import threading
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


def _populate_thread(store: WorkStore, shelf: ChatShelf, thread_id: str, marker: str) -> None:
    """Create sessions, turns, summary, event and later message for a thread.

    Args:
        store: The WorkStore.
        shelf: The ChatShelf.
        thread_id: The thread to populate.
        marker: Unique text marker for this thread's data.
    """
    session = store.lead_session(thread_id, "full", "web")

    # A parent turn
    parent_turn = store.add_turn(session, None, "owner", f"parent {marker}")

    # Two children sharing the parent
    store.add_turn(session, parent_turn.id, "lead", f"child1 {marker}")
    store.add_turn(session, parent_turn.id, "lead", f"child2 {marker}")

    # A tool turn
    store.add_turn(session, None, "tool", f"tool {marker}", tool="calc")

    # A summary
    store.save_summary(thread_id, "full", f"summary {marker}", parent_turn.id)

    # An event
    store._write(
        "INSERT INTO thread_events (thread_id, session_id, from_state, to_state, "
        "cause, actor, time) VALUES (?, ?, ?, ?, ?, ?, ?)",
        thread_id,
        session["id"],
        "idle",
        "working",
        "test",
        "engine",
        store.now(),
    )

    # A later saved message - insert directly via _write as LaterBox.add is a stub
    later_id = f"L-{thread_id[:8]}-{marker}"
    store._write(
        "INSERT INTO later_messages (id, thread_id, text, created) VALUES (?, ?, ?, ?)",
        later_id,
        thread_id,
        f"later {marker}",
        store.now(),
    )


class TestChatIsolation:
    """Tests for purging one chat without affecting another."""

    def _setup_store(self) -> tuple[WorkStore, ChatShelf, callable]:
        """Create a store with a fixed clock."""
        clock_get, clock_set = _clock_factory()
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        store = WorkStore(conn, clock_get)
        store.conn.execute(LATER_SCHEMA)
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        return store, shelf, clock_set

    def test_purge_removes_one_chat_keeps_other(self) -> None:
        """Purging the first chat leaves the second chat's rows intact."""
        store, shelf, clock_set = self._setup_store()

        marker1 = "THREAD_ONE_MARKER_abc123"
        marker2 = "THREAD_TWO_MARKER_def456"

        tid1 = store.open_thread("atlas", "First Chat")
        tid2 = store.open_thread("atlas", "Second Chat")

        _populate_thread(store, shelf, tid1, marker1)
        _populate_thread(store, shelf, tid2, marker2)

        # Mark both as deleted
        shelf.delete(tid1)
        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid2)

        # Count rows before purge for thread 2
        def count_rows(thread_id: str) -> dict[str, int]:
            rows: dict[str, int] = {}
            for table in store._rows(
                "SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'"
            ):
                tname = table["name"]
                if tname == "chat_shelf":
                    continue
                columns = store._rows(f"PRAGMA table_info({tname})")
                has_tid = any(c["name"] == "thread_id" for c in columns)
                if not has_tid:
                    continue
                count = store._one(
                    f"SELECT COUNT(*) as cnt FROM {tname} WHERE thread_id = ?",
                    thread_id,
                )
                rows[tname] = count["cnt"]
            return rows

        before2 = count_rows(tid2)

        # Advance clock past KEEP_DAYS so the first chat is due
        clock_set(datetime(2025, 2, 2, 12, 0, 0, tzinfo=UTC))

        # Purge only the first chat
        shelf.purge(tid1)

        # Count rows after purge for thread 2
        after2 = count_rows(tid2)

        # Thread 2 rows must be unchanged
        for tname, cnt in before2.items():
            assert after2[tname] == cnt, f"Row count changed for {tname}"

    def test_purge_removes_all_text_of_purged_thread(self) -> None:
        """The purged thread's marker is gone from every text column of every table."""
        store, shelf, clock_set = self._setup_store()

        marker1 = "PURGE_ME_MARKER_xyz789"
        marker2 = "KEEP_ME_MARKER_uvw012"

        tid1 = store.open_thread("atlas", "Purge Me")
        tid2 = store.open_thread("atlas", "Keep Me")

        _populate_thread(store, shelf, tid1, marker1)
        _populate_thread(store, shelf, tid2, marker2)

        shelf.delete(tid1)
        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid2)

        clock_set(datetime(2025, 2, 2, 12, 0, 0, tzinfo=UTC))
        shelf.purge(tid1)

        # Walk every table and check no text column contains marker1
        tables = store._rows(
            "SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'"
        )
        for table in tables:
            tname = table["name"]
            if tname == "chat_shelf":
                continue
            columns = store._rows(f"PRAGMA table_info({tname})")
            text_cols = [c["name"] for c in columns if c["type"] == "TEXT"]
            for col in text_cols:
                found = store._rows(
                    f"SELECT * FROM {tname} WHERE {col} LIKE ?",
                    f"%{marker1}%",
                )
                assert found == [], f"{marker1} found in {tname}.{col}"

        # marker2 must still exist somewhere
        found2 = store._rows(
            "SELECT * FROM turns WHERE text LIKE ?",
            f"%{marker2}%",
        )
        assert len(found2) > 0, f"{marker2} should still exist in turns"

    def test_purge_foreign_key_check_empty(self) -> None:
        """After purge, foreign_key_check returns no violations."""
        store, shelf, clock_set = self._setup_store()

        marker = "FK_CHECK_MARKER_ghi345"

        tid1 = store.open_thread("atlas", "FK Test")
        tid2 = store.open_thread("atlas", "Keep FK")

        _populate_thread(store, shelf, tid1, marker)
        _populate_thread(store, shelf, tid2, marker)

        shelf.delete(tid1)
        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid2)

        clock_set(datetime(2025, 2, 2, 12, 0, 0, tzinfo=UTC))
        shelf.purge(tid1)

        violations = store._rows("PRAGMA foreign_key_check")
        assert violations == [], f"Foreign key violations: {violations}"

    def test_purge_two_threads_different_markers(self) -> None:
        """Purging thread 1 leaves thread 2's unique marker in all text rows."""
        store, shelf, clock_set = self._setup_store()

        marker1 = "DELETE_ME_MARKER_jkl678"
        marker2 = "SURVIVE_ME_MARKER_mno901"

        tid1 = store.open_thread("atlas", "Thread One")
        tid2 = store.open_thread("atlas", "Thread Two")

        _populate_thread(store, shelf, tid1, marker1)
        _populate_thread(store, shelf, tid2, marker2)

        shelf.delete(tid1)
        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid2)

        clock_set(datetime(2025, 2, 2, 12, 0, 0, tzinfo=UTC))
        shelf.purge(tid1)

        # Check all text columns across all tables for marker1
        tables = store._rows(
            "SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'"
        )
        for table in tables:
            tname = table["name"]
            if tname == "chat_shelf":
                continue
            columns = store._rows(f"PRAGMA table_info({tname})")
            text_cols = [c["name"] for c in columns if c["type"] == "TEXT"]
            for col in text_cols:
                found = store._rows(
                    f"SELECT * FROM {tname} WHERE {col} LIKE ?",
                    f"%{marker1}%",
                )
                assert found == [], f"{marker1} still in {tname}.{col}"

        # marker2 must survive in turns
        found2 = store._rows(
            "SELECT * FROM turns WHERE text LIKE ?",
            f"%{marker2}%",
        )
        assert len(found2) > 0, f"{marker2} should survive in turns"

        # marker2 must survive in thread_summaries
        found2_sum = store._rows(
            "SELECT * FROM thread_summaries WHERE text LIKE ?",
            f"%{marker2}%",
        )
        assert len(found2_sum) > 0, f"{marker2} should survive in thread_summaries"

        # marker2 must survive in later_messages
        found2_lat = store._rows(
            "SELECT * FROM later_messages WHERE text LIKE ?",
            f"%{marker2}%",
        )
        assert len(found2_lat) > 0, f"{marker2} should survive in later_messages"

    def test_purge_removes_turns_sessions_summaries_later(self) -> None:
        """Purging removes all turns, sessions, summaries and later messages for one thread."""
        store, shelf, clock_set = self._setup_store()

        marker1 = "REMOVE_ME_MARKER_pqr234"
        marker2 = "SURVIVE_MARKER_stu567"

        tid1 = store.open_thread("atlas", "Remove Me")
        tid2 = store.open_thread("atlas", "Survive")

        _populate_thread(store, shelf, tid1, marker1)
        _populate_thread(store, shelf, tid2, marker2)

        shelf.delete(tid1)
        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid2)

        # Count rows for thread 1 before purge
        counts1_before: dict[str, int] = {}
        for tname in ["turns", "sessions", "thread_summaries", "thread_events", "later_messages"]:
            cnt = store._one(f"SELECT COUNT(*) as cnt FROM {tname} WHERE thread_id = ?", tid1)
            counts1_before[tname] = cnt["cnt"]

        # Count rows for thread 2 before purge
        counts2_before: dict[str, int] = {}
        for tname in ["turns", "sessions", "thread_summaries", "thread_events", "later_messages"]:
            cnt = store._one(f"SELECT COUNT(*) as cnt FROM {tname} WHERE thread_id = ?", tid2)
            counts2_before[tname] = cnt["cnt"]

        clock_set(datetime(2025, 2, 2, 12, 0, 0, tzinfo=UTC))
        shelf.purge(tid1)

        # Thread 1 rows should be gone
        for tname, _cnt in counts1_before.items():
            remaining = store._one(f"SELECT COUNT(*) as cnt FROM {tname} WHERE thread_id = ?", tid1)
            assert remaining["cnt"] == 0, f"{tname} still has rows for tid1"

        # Thread 2 rows should be unchanged
        for tname, cnt in counts2_before.items():
            remaining = store._one(f"SELECT COUNT(*) as cnt FROM {tname} WHERE thread_id = ?", tid2)
            assert remaining["cnt"] == cnt, f"{tname} count changed for tid2"

    def test_purge_with_threading(self) -> None:
        """Purge runs correctly even when threads interact with the store."""
        store, shelf, clock_set = self._setup_store()

        marker1 = "THREAD_MARKER_thr001"
        marker2 = "THREAD_MARKER_thr002"

        tid1 = store.open_thread("atlas", "Thread A")
        tid2 = store.open_thread("atlas", "Thread B")

        _populate_thread(store, shelf, tid1, marker1)
        _populate_thread(store, shelf, tid2, marker2)

        shelf.delete(tid1)
        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid2)

        clock_set(datetime(2025, 2, 2, 12, 0, 0, tzinfo=UTC))

        def purge_thread1() -> None:
            shelf.purge(tid1)

        def read_thread2() -> list[dict]:
            return store.turns(tid2)

        purge_done = threading.Event()

        def reader() -> None:
            _ = read_thread2()
            purge_done.set()

        t1 = threading.Thread(target=purge_thread1)
        t2 = threading.Thread(target=reader)
        t1.start()
        t2.start()
        t2.join(timeout=5)
        t1.join(timeout=5)

        assert purge_done.is_set()

        # Verify thread 2 still has its turns
        turns2 = store.turns(tid2)
        assert len(turns2) > 0
        for turn in turns2:
            assert marker2 in turn.text
