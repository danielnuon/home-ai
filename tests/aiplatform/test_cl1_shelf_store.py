"""Tests for ChatShelf state, pin, archive, delete, put_back, and away."""

import sqlite3
import threading
from datetime import UTC, datetime

import pytest

from aiplatform.pipeline_engine.chat_shelf import ChatShelf, ShelfError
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


class TestShelfDefaults:
    """Tests for default shelf state."""

    def test_unknown_thread_has_defaults(self) -> None:
        """A chat without a row has the defaults."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        state = shelf.state("unknown")
        assert state.pinned is False
        assert state.archived_at is None
        assert state.deleted_at is None

    def test_away_is_empty(self) -> None:
        """away() is empty when no chats are archived or deleted."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        assert shelf.away() == {}


class TestPinArchivePutBack:
    """Tests for pin, archive, and put back."""

    def test_pin_stays_after_archive_and_put_back(self) -> None:
        """Pin, archive, put back: the pin is still there and the chat isn't in away()."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Test")

        shelf.pin(tid, True)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.archive(tid)
        shelf.put_back(tid)

        state = shelf.state(tid)
        assert state.pinned is True
        assert state.archived_at is None
        assert state.deleted_at is None
        assert shelf.away() == {}

    def test_unpin(self) -> None:
        """Unpinning works."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Test")

        shelf.pin(tid, True)
        shelf.pin(tid, False)
        state = shelf.state(tid)
        assert state.pinned is False


class TestDuplicateArchiveDelete:
    """Tests for duplicate archive and delete."""

    def test_duplicate_archive_keeps_first_time(self) -> None:
        """Archiving a second time with a later clock keeps the first time."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Test")

        first_time = clock_get()
        shelf.archive(tid)
        state = shelf.state(tid)
        assert state.archived_at == first_time.isoformat()

        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))
        shelf.archive(tid)
        state = shelf.state(tid)
        assert state.archived_at == first_time.isoformat()

    def test_duplicate_delete_keeps_first_time(self) -> None:
        """Deleting a second time with a later clock keeps the first time."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        unindexed: list[str] = []
        shelf = ChatShelf(store, lambda _: False, lambda tid: unindexed.append(tid))
        tid = store.open_thread("atlas", "Test")

        first_time = clock_get()
        shelf.delete(tid)
        state = shelf.state(tid)
        assert state.deleted_at == first_time.isoformat()

        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid)
        state = shelf.state(tid)
        assert state.deleted_at == first_time.isoformat()


class TestDeleteBehavior:
    """Tests for delete behavior."""

    def test_delete_calls_unindex(self) -> None:
        """delete calls unindex with the id, both times."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        unindexed: list[str] = []
        shelf = ChatShelf(store, lambda _: False, lambda tid: unindexed.append(tid))
        tid = store.open_thread("atlas", "Test")

        shelf.delete(tid)
        assert unindexed == [tid]

        clock_set(datetime(2025, 2, 1, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid)
        assert unindexed == [tid, tid]

    def test_kind_case_raises_not_a_chat(self) -> None:
        """A thread opened with kind='case' is refused with NOT_A_CHAT."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        unindexed: list[str] = []
        shelf = ChatShelf(store, lambda _: False, lambda tid: unindexed.append(tid))
        tid = store.open_thread("atlas", "Test", kind="case")

        with pytest.raises(ShelfError, match="This chat belongs to other work"):
            shelf.delete(tid)
        assert unindexed == []

    def test_unknown_id_raises_key_error(self) -> None:
        """An unknown id raises KeyError."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        unindexed: list[str] = []
        shelf = ChatShelf(store, lambda _: False, lambda tid: unindexed.append(tid))

        with pytest.raises(KeyError):
            shelf.delete("nonexistent")
        assert unindexed == []


class TestUnindexLockFree:
    """Tests for unindex running with lock free."""

    def test_unindex_runs_with_lock_free(self) -> None:
        """unindex runs with the lock free: unindex starts another thread which takes store.lock."""
        clock_get, _ = _clock_factory()
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        store = WorkStore(conn, clock_get)

        lock_acquired = threading.Event()

        def unindex_with_lock(tid: str) -> None:
            got = store.lock.acquire(timeout=2)
            if got:
                lock_acquired.set()
                store.lock.release()

        shelf = ChatShelf(store, lambda _: False, unindex_with_lock)
        tid = store.open_thread("atlas", "Test")
        shelf.delete(tid)
        assert lock_acquired.is_set(), "unindex should have acquired the lock while it was free"


class TestArchiveAndDelete:
    """Tests for archive and delete combined."""

    def test_both_times_set(self) -> None:
        """A chat that is archived and deleted has both times."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Test")

        shelf.archive(tid)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid)

        state = shelf.state(tid)
        assert state.archived_at is not None
        assert state.deleted_at is not None

    def test_put_back_clears_both(self) -> None:
        """put_back clears both archived_at and deleted_at."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Test")

        shelf.archive(tid)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid)
        shelf.put_back(tid)

        state = shelf.state(tid)
        assert state.archived_at is None
        assert state.deleted_at is None


class TestIsolation:
    """Tests for chat isolation."""

    def test_state_one_chat_no_other(self) -> None:
        """state of one chat never shows another's."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid1 = store.open_thread("atlas", "Test1")
        tid2 = store.open_thread("atlas", "Test2")

        shelf.pin(tid1, True)
        state1 = shelf.state(tid1)
        state2 = shelf.state(tid2)
        assert state1.pinned is True
        assert state2.pinned is False

    def test_away_one_chat_no_other(self) -> None:
        """away of one chat never shows another's."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid1 = store.open_thread("atlas", "Test1")
        tid2 = store.open_thread("atlas", "Test2")

        shelf.archive(tid1)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid2)

        away = shelf.away()
        assert tid1 in away
        assert tid2 in away
        assert away[tid1].archived_at is not None
        assert away[tid2].deleted_at is not None


class TestSecondShelf:
    """Tests for second ChatShelf on same store."""

    def test_second_shelf_sees_same_rows(self) -> None:
        """A second ChatShelf on the same store sees the same rows."""
        clock_get, clock_set = _clock_factory()
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        store = WorkStore(conn, clock_get)

        shelf1 = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Test")

        shelf1.pin(tid, True)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf1.archive(tid)

        shelf2 = ChatShelf(store, lambda _: False, lambda _: None)
        state = shelf2.state(tid)
        assert state.pinned is True
        assert state.archived_at is not None
