"""Tests for ChatShelf.sweep: selects due chats, skips busy and unindex-failing ones."""

import sqlite3
from datetime import UTC, datetime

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


def _make_store() -> tuple[WorkStore, datetime, callable]:
    """Create an in-memory WorkStore with a movable clock."""
    clock_get, clock_set = _clock_factory()
    conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
    store = WorkStore(conn, clock_get)
    return store, clock_get, clock_set


class TestSweepSelectsDue:
    """Sweep selects only due conversations and skips obstacles."""

    def test_sweep_skips_busy_and_unindex_failing(self) -> None:
        """Sweep skips busy chats and chats whose unindex raises OSError."""
        store, _clock_get, clock_set = _make_store()
        busy_ids: list[str] = []
        unindex_fail_count: list[int] = [0]

        def busy(tid: str) -> bool:
            return tid in busy_ids

        def unindex(tid: str) -> None:
            unindex_fail_count[0] += 1
            if tid == "TH-UNINDEXFAIL":
                raise OSError("search unavailable")

        shelf = ChatShelf(store, busy, unindex)

        # Fresh conversation (not deleted, not temporary)
        fresh = store.open_thread("alice", "Fresh")
        # Archived conversation (not deleted, not temporary)
        archived = store.open_thread("alice", "Archived")
        shelf.archive(archived)
        # Due temporary chat (temporary, started long ago)
        clock_set(datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC))
        due_temp = store.open_thread("alice", "DueTemp", temporary=True)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        # Due deleted conversation (deleted > KEEP_DAYS ago)
        clock_set(datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC))
        due_del = store.open_thread("alice", "DueDel")
        shelf.delete(due_del)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        # Busy deleted conversation (deleted > KEEP_DAYS ago but busy)
        clock_set(datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC))
        busy_del = store.open_thread("alice", "BusyDel")
        shelf.delete(busy_del)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))
        # Unindex-failing due deleted conversation
        clock_set(datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC))
        unindex_fail = store.open_thread("alice", "UnindexFail")
        shelf.delete(unindex_fail)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))

        # Set busy on busy_del and mark unindex_fail for unindex failure
        busy_ids.append(busy_del)

        # First sweep: should return due_temp and due_del only
        gone = shelf.sweep()
        gone_set = set(gone)
        # due_temp and due_del should be gone
        assert due_temp in gone_set
        assert due_del in gone_set
        # busy_del should NOT be gone (busy)
        assert busy_del not in gone_set
        # unindex_fail should NOT be gone (unindex raised OSError)
        assert unindex_fail not in gone_set
        # fresh and archived should NOT be gone
        assert fresh not in gone_set
        assert archived not in gone_set
        # Exactly 2 gone
        assert len(gone) == 2

        # Second sweep: remove obstacles (clear busy, clear unindex failure)
        busy_ids.clear()
        unindex_fail_count[0] = 0
        # Now unindex will succeed for unindex_fail
        gone2 = shelf.sweep()
        gone2_set = set(gone2)
        # unindex_fail should now be gone
        assert unindex_fail in gone2_set
        # busy_del should now be gone
        assert busy_del in gone2_set
        # Exactly 2 more gone
        assert len(gone2) == 2

        # All eligible chats are now gone; third sweep returns nothing
        gone3 = shelf.sweep()
        assert gone3 == []

    def test_sweep_preserves_ineligible_rows(self) -> None:
        """Sweep preserves every ineligible row in the store."""
        store, _clock_get, clock_set = _make_store()

        def busy(tid: str) -> bool:
            return False

        def unindex(tid: str) -> None:
            pass

        shelf = ChatShelf(store, busy, unindex)

        # Create a fresh conversation
        fresh = store.open_thread("alice", "Fresh")
        # Create a due temporary
        clock_set(datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC))
        due_temp = store.open_thread("alice", "DueTemp", temporary=True)
        clock_set(datetime(2025, 1, 2, 12, 0, 0, tzinfo=UTC))

        gone = shelf.sweep()
        assert set(gone) == {due_temp}

        # Verify fresh is still in the store
        fresh_thread = store.thread(fresh)
        assert fresh_thread is not None
        assert fresh_thread["id"] == fresh
        assert fresh_thread["kind"] == "conversation"
        assert fresh_thread["title"] == "Fresh"

        # Verify due_temp is gone from the store
        due_thread = store.thread(due_temp)
        assert due_thread is None

        # Verify the chat_shelf row for fresh is still there
        shelf_state = shelf.state(fresh)
        assert shelf_state.pinned is False
        assert shelf_state.archived_at is None
        assert shelf_state.deleted_at is None
