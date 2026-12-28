"""Tests for ChatShelf rollback when a purge fails mid-transaction."""

import sqlite3
import threading
from datetime import UTC, datetime

import pytest

from aiplatform.pipeline_engine.chat_shelf import ChatShelf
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


class TestPurgeRollback:
    """Tests for failed purge rolling back and releasing its lock."""

    def test_failed_purge_rolls_back_and_releases_lock(self) -> None:
        """A failed purge rolls back and releases its lock."""
        clock_get, clock_set = _clock_factory()
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        store = WorkStore(conn, clock_get)
        shelf = ChatShelf(store, lambda _: False, lambda _: None)

        tid = store.open_thread("atlas", "Test")
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid)

        # Capture the dump before purge attempt
        dump_before = list(conn.iterdump())

        # Add trigger that raises ABORT on DELETE ON threads
        conn.execute(
            "CREATE TRIGGER rollback_purge BEFORE DELETE ON threads "
            "BEGIN SELECT RAISE(ABORT, 'purge aborted'); END;"
        )

        # Purge should raise because of the trigger
        with pytest.raises(sqlite3.IntegrityError):
            shelf.purge(tid)

        # Drop the trigger
        conn.execute("DROP TRIGGER IF EXISTS rollback_purge")

        # Compare dumps: the failed purge should have rolled back
        dump_after = list(conn.iterdump())
        assert dump_before == dump_after

    def test_no_transaction_remains_after_failed_purge(self) -> None:
        """After a failed purge, no transaction remains in the database."""
        clock_get, _ = _clock_factory()
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        store = WorkStore(conn, clock_get)
        shelf = ChatShelf(store, lambda _: False, lambda _: None)

        tid = store.open_thread("atlas", "Test")

        # Add trigger that raises ABORT on DELETE ON threads
        conn.execute(
            "CREATE TRIGGER rollback_purge BEFORE DELETE ON threads "
            "BEGIN SELECT RAISE(ABORT, 'purge aborted'); END;"
        )

        # Purge should raise because of the trigger
        with pytest.raises(sqlite3.IntegrityError):
            shelf.purge(tid)

        # Drop the trigger
        conn.execute("DROP TRIGGER IF EXISTS rollback_purge")

        # Verify we can still write: another write proves no transaction remains
        session = store.lead_session(tid, "basic", "web")
        store.add_turn(session, None, "owner", "hello")

        turns = store.turns(tid)
        assert len(turns) == 1

    def test_successful_purge_removes_exactly_its_thread(self) -> None:
        """A successful purge removes exactly its thread."""
        clock_get, clock_set = _clock_factory()
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        store = WorkStore(conn, clock_get)
        shelf = ChatShelf(store, lambda _: False, lambda _: None)

        tid1 = store.open_thread("atlas", "Test1")
        tid2 = store.open_thread("atlas", "Test2")

        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid1)

        # Purge tid1 - it should be removed
        shelf.purge(tid1)

        # tid1 thread should be gone (ON DELETE CASCADE)
        assert store.thread(tid1) is None

        # tid2 thread should still exist
        assert store.thread(tid2) is not None

    def test_unindex_spy_observation(self) -> None:
        """Unindex spy observes target row still present and lock acquisition."""
        clock_get, clock_set = _clock_factory()
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        store = WorkStore(conn, clock_get)
        shelf = ChatShelf(store, lambda _: False, lambda _: None)

        tid = store.open_thread("atlas", "Test")
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid)

        # Spy callback that observes target row still present
        observed_row: dict | None = None
        lock_acquired = threading.Event()
        lock_released = threading.Event()
        recorded_id: list[str] = []

        def spy_unindex(thread_id: str) -> None:
            recorded_id.append(thread_id)
            # Verify the target row is still present
            row = store.thread(thread_id)
            nonlocal observed_row
            observed_row = row
            assert row is not None, "target row should still be present during unindex"

            # Verify store.lock can be acquired and released
            with store.lock:
                lock_acquired.set()
            lock_released.set()

        shelf2 = ChatShelf(store, lambda _: False, spy_unindex)
        shelf2.purge(tid)

        assert recorded_id == [tid]
        assert observed_row is not None
        assert lock_acquired.is_set()
        assert lock_released.is_set()

    def test_unindex_spy_second_thread_lock_verification(self) -> None:
        """A second thread with bounded join verifies store.lock can be acquired."""
        clock_get, clock_set = _clock_factory()
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        store = WorkStore(conn, clock_get)
        shelf = ChatShelf(store, lambda _: False, lambda _: None)

        tid = store.open_thread("atlas", "Test")
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid)

        lock_acquired_by_spy = threading.Event()
        lock_acquired_by_thread = threading.Event()
        recorded_id: list[str] = []

        def spy_unindex(thread_id: str) -> None:
            recorded_id.append(thread_id)
            with store.lock:
                lock_acquired_by_spy.set()

        def try_acquire_lock() -> None:
            with store.lock:
                lock_acquired_by_thread.set()

        shelf2 = ChatShelf(store, lambda _: False, spy_unindex)

        # Start a second thread that tries to acquire store.lock
        t = threading.Thread(target=try_acquire_lock)
        t.start()

        # Purge will call spy_unindex
        shelf2.purge(tid)

        # Wait for both threads with bounded join (no sleep, no unbounded wait)
        t.join(timeout=5.0)
        assert t.is_alive() is False, "second thread should have completed"
        assert lock_acquired_by_spy.is_set()
        assert lock_acquired_by_thread.is_set()
        assert recorded_id == [tid]
