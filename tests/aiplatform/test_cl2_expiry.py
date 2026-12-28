"""Tests for ChatShelf.gone_at and ChatShelf.due expiry boundaries."""

import sqlite3
from datetime import UTC, datetime, timedelta

from aiplatform.pipeline_engine.chat_shelf import KEEP_DAYS, TEMPORARY_HOURS, ChatShelf
from aiplatform.pipeline_engine.store import WorkStore


def _clock_factory() -> tuple[callable, callable]:
    """Return a clock getter and setter that share state."""
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)

    def get() -> datetime:
        return now

    def set_dt(dt: datetime) -> None:
        nonlocal now
        now = dt

    return get, set_dt


class TestNormalKeptChat:
    """Tests for a normal kept chat with no deadline."""

    def test_gone_at_is_none(self) -> None:
        """A normal kept chat has gone_at of None."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Normal chat")
        thread = store.thread(tid)
        assert shelf.gone_at(thread) is None

    def test_due_is_false(self) -> None:
        """A normal kept chat is not due."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Normal chat")
        thread = store.thread(tid)
        assert shelf.due(thread) is False


class TestDeletedChatExpiry:
    """Tests for a deleted chat's expiry at the 30-day boundary."""

    def test_gone_at_29_days_23_hours(self) -> None:
        """Deleted 29 days 23 hours ago: gone_at is 23 hours from now."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Deleted chat")
        shelf.delete(tid)
        deleted_at = datetime.fromisoformat(store.thread(tid)["deleted_at"])
        clock_set(deleted_at + timedelta(days=29, hours=23))
        thread = store.thread(tid)
        expected = deleted_at + timedelta(days=KEEP_DAYS)
        assert shelf.gone_at(thread) == expected
        assert shelf.due(thread) is False

    def test_gone_at_exactly_30_days(self) -> None:
        """Deleted exactly 30 days ago: gone_at is now and due is True."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Deleted chat")
        shelf.delete(tid)
        deleted_at = datetime.fromisoformat(store.thread(tid)["deleted_at"])
        clock_set(deleted_at + timedelta(days=KEEP_DAYS))
        thread = store.thread(tid)
        expected = deleted_at + timedelta(days=KEEP_DAYS)
        assert shelf.gone_at(thread) == expected
        assert shelf.due(thread) is True


class TestTemporaryChatExpiry:
    """Tests for a temporary chat's expiry at the 24-hour boundary."""

    def test_gone_at_23_hours_59_minutes(self) -> None:
        """Temporary chat 23h59m old: gone_at is 1 minute from now."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Temp chat", temporary=True)
        created_at = datetime.fromisoformat(store.thread(tid)["created"])
        clock_set(created_at + timedelta(hours=23, minutes=59))
        thread = store.thread(tid)
        expected = created_at + timedelta(hours=TEMPORARY_HOURS)
        assert shelf.gone_at(thread) == expected
        assert shelf.due(thread) is False

    def test_gone_at_exactly_24_hours(self) -> None:
        """Temporary chat exactly 24 hours old: gone_at is now and due is True."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Temp chat", temporary=True)
        created_at = datetime.fromisoformat(store.thread(tid)["created"])
        clock_set(created_at + timedelta(hours=TEMPORARY_HOURS))
        thread = store.thread(tid)
        expected = created_at + timedelta(hours=TEMPORARY_HOURS)
        assert shelf.gone_at(thread) == expected
        assert shelf.due(thread) is True

    def test_temporary_respects_creation_not_activity(self) -> None:
        """A temporary chat's expiry is from creation, not last activity."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Temp chat", temporary=True)
        created_at = datetime.fromisoformat(store.thread(tid)["created"])
        clock_set(created_at + timedelta(hours=12))
        store.set_thread(tid, last_activity=created_at + timedelta(hours=10))
        clock_set(created_at + timedelta(hours=23, minutes=59))
        thread = store.thread(tid)
        expected = created_at + timedelta(hours=TEMPORARY_HOURS)
        assert shelf.gone_at(thread) == expected


class TestKeptFormerTemporaryChat:
    """Tests for a former temporary chat that was kept (pinned)."""

    def test_gone_at_is_none_when_kept(self) -> None:
        """A kept former temporary chat has gone_at of None."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Former temp", temporary=True)
        shelf.pin(tid, True)
        thread = store.thread(tid)
        assert shelf.gone_at(thread) is None
        assert shelf.due(thread) is False


class TestUndeletedChatNoDeadline:
    """Tests for an undeleted chat with no deadline."""

    def test_gone_at_is_none(self) -> None:
        """An undeleted normal chat has gone_at of None."""
        clock_get, _ = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Active chat")
        thread = store.thread(tid)
        assert shelf.gone_at(thread) is None
        assert shelf.due(thread) is False


class TestTemporaryAlsoDeleted:
    """Tests for a temporary chat that is also deleted."""

    def test_earlier_deadline_wins(self) -> None:
        """A temp chat that is deleted: the earlier of temp expiry or delete+30d wins."""
        clock_get, clock_set = _clock_factory()
        store = WorkStore(
            sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False),
            clock_get,
        )
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Temp deleted", temporary=True)
        created_at = datetime.fromisoformat(store.thread(tid)["created"])
        shelf.delete(tid)
        deleted_at = datetime.fromisoformat(store.thread(tid)["deleted_at"])
        # Set clock past both deadlines: temp at 24h, delete at 30d
        clock_set(deleted_at + timedelta(days=31))
        thread = store.thread(tid)
        # The earlier deadline wins: temp expiry (24h from creation)
        temp_expiry = created_at + timedelta(hours=TEMPORARY_HOURS)
        keep_expiry = deleted_at + timedelta(days=KEEP_DAYS)
        expected = min(temp_expiry, keep_expiry)
        assert shelf.gone_at(thread) == expected
        assert shelf.due(thread) is True
