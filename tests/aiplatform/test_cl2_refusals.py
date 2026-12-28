"""Tests for ChatShelf.purge refusal reasons.

Tests that purge refuses to delete a chat that is live, archived, not a conversation,
or busy, and that an unknown chat id raises KeyError. Also tests the order of checks
when conditions combine and that a mid-operation state change leaves database rows intact.
"""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.pipeline_engine.chat_shelf import (
    NOT_A_CHAT,
    NOT_DELETED,
    WRITING,
    ChatShelf,
    ShelfError,
)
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


def _dump(conn: sqlite3.Connection) -> list[tuple]:
    """Full dump of the database for diffing before and after a purge attempt."""
    result: list[tuple] = []
    for table in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        for row in conn.execute(f"SELECT * FROM {table[0]}"):
            result.append((table[0], dict(row)))
    return result


class TestPurgeRefusals:
    """Tests for ChatShelf.purge refusal reasons."""

    def test_live_chat_refuses_not_deleted(self) -> None:
        """Purging a live chat raises ShelfError with NOT_DELETED."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )

        def unindex(_):
            return None  # type: ignore[assignment]

        shelf = ChatShelf(store, lambda _: False, unindex)
        tid = store.open_thread("atlas", "Test")

        before = _dump(store.conn)
        with pytest.raises(ShelfError) as exc:
            shelf.purge(tid)
        assert exc.value.args[0] == NOT_DELETED
        assert _dump(store.conn) == before

    def test_archived_chat_refuses_not_deleted(self) -> None:
        """Purging an archived chat raises ShelfError with NOT_DELETED."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )

        def unindex(_):
            return None  # type: ignore[assignment]

        shelf = ChatShelf(store, lambda _: False, unindex)
        tid = store.open_thread("atlas", "Test")

        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.archive(tid)

        before = _dump(store.conn)
        with pytest.raises(ShelfError) as exc:
            shelf.purge(tid)
        assert exc.value.args[0] == NOT_DELETED
        assert _dump(store.conn) == before

    def test_non_conversation_refuses_not_a_chat(self) -> None:
        """Purging a non-conversation thread raises ShelfError with NOT_A_CHAT."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )

        def unindex(_):
            return None  # type: ignore[assignment]

        shelf = ChatShelf(store, lambda _: False, unindex)
        tid = store.open_thread("atlas", "Test", kind="case")

        before = _dump(store.conn)
        with pytest.raises(ShelfError) as exc:
            shelf.purge(tid)
        assert exc.value.args[0] == NOT_A_CHAT
        assert _dump(store.conn) == before

    def test_unknown_chat_raises_key_error(self) -> None:
        """Purging an unknown chat raises KeyError with the id in args."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )

        def unindex(_):
            return None  # type: ignore[assignment]

        shelf = ChatShelf(store, lambda _: False, unindex)

        with pytest.raises(KeyError) as exc:
            shelf.purge("TH-UNKNOWN")
        assert "TH-UNKNOWN" in exc.value.args

    def test_busy_deleted_chat_refuses_writing(self) -> None:
        """Purging a busy deleted chat raises ShelfError with WRITING."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )

        def unindex(_):
            return None  # type: ignore[assignment]

        shelf = ChatShelf(store, lambda _: True, unindex)
        tid = store.open_thread("atlas", "Test")

        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid)

        before = _dump(store.conn)
        with pytest.raises(ShelfError) as exc:
            shelf.purge(tid)
        assert exc.value.args[0] == WRITING
        assert _dump(store.conn) == before

    def test_not_deleted_and_busy_test_order(self) -> None:
        """When a chat is both not deleted and busy, one error is raised first."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )

        def unindex(_):
            return None  # type: ignore[assignment]

        shelf = ChatShelf(store, lambda _: True, unindex)
        tid = store.open_thread("atlas", "Test")

        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.archive(tid)

        before = _dump(store.conn)
        with pytest.raises(ShelfError) as exc:
            shelf.purge(tid)
        assert exc.value.args[0] == NOT_DELETED
        assert _dump(store.conn) == before

    def test_busy_becomes_true_mid_purge(self) -> None:
        """Busy callback becomes true at second check; unindex called once but DB rows remain."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        call_count = [0]

        def busy(thread_id: str) -> bool:
            call_count[0] += 1
            return call_count[0] > 1

        unindex_calls: list[str] = []

        def unindex(thread_id: str) -> None:
            unindex_calls.append(thread_id)

        shelf = ChatShelf(store, busy, unindex)
        tid = store.open_thread("atlas", "Test")

        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        shelf.delete(tid)

        before = _dump(store.conn)
        with pytest.raises(ShelfError) as exc:
            shelf.purge(tid)
        assert exc.value.args[0] == WRITING
        assert len(unindex_calls) == 1
        assert _dump(store.conn) == before
