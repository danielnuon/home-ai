"""Offline purge tests: linked rows when the source conversation goes away."""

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


def _make_store() -> WorkStore:
    """Create a WorkStore with an in-memory SQLite database."""
    clock_get, _ = _clock_factory()
    conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
    store = WorkStore(conn, clock_get)
    return store


class TestPurgeTarget:
    """Tests for purging a target conversation and its linked rows."""

    def test_purge_target_removes_target_from_threads(self) -> None:
        """After purge, the target thread no longer exists."""
        store = _make_store()
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Target")

        shelf.delete(tid)
        store.conn.execute(LATER_SCHEMA)

        shelf.purge(tid)

        assert store.thread(tid) is None

    def test_purge_target_child_parent_thread_becomes_none(self) -> None:
        """Child chat with parent_thread=target has parent_thread set to None after purge."""
        store = _make_store()
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        target_tid = store.open_thread("atlas", "Target")
        child_tid = store.open_thread("atlas", "Child", parent_thread=target_tid)

        shelf.delete(target_tid)
        store.conn.execute(LATER_SCHEMA)

        shelf.purge(target_tid)

        child = store.thread(child_tid)
        assert child is not None
        assert child["parent_thread"] is None

    def test_purge_target_work_rows_thread_id_becomes_none(self) -> None:
        """Linked work rows have only thread_id changed to None after purge."""
        store = _make_store()
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Target")
        now = store.now()

        # Insert a route row pointing at the target
        store.conn.execute(
            "INSERT INTO routes (id, message_sha256, source, decision, thread_id, time) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("R1", "abc123", "web_chat", "proceed", tid, now),
        )

        # Insert an idea row pointing at the target
        store.conn.execute(
            "INSERT INTO ideas (id, slug, thread_id, state, data_class, created, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("I1", "slug-1", tid, "open", "public", now, now),
        )

        # Insert a task row pointing at the target
        store.conn.execute(
            "INSERT INTO tasks (id, parent, role, state, time_box, tokens_used, usd_used, "
            "thread_id, session_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("T1", "T0", "engineer", "idle", None, 0, 0.0, tid, None),
        )

        shelf.delete(tid)
        store.conn.execute(LATER_SCHEMA)

        shelf.purge(tid)

        route = store._one("SELECT * FROM routes WHERE id = ?", ("R1",))
        assert route is not None
        assert route["thread_id"] is None
        assert route["message_sha256"] == "abc123"
        assert route["source"] == "web_chat"
        assert route["decision"] == "proceed"
        assert route["time"] == now

        idea = store._one("SELECT * FROM ideas WHERE id = ?", ("I1",))
        assert idea is not None
        assert idea["thread_id"] is None
        assert idea["slug"] == "slug-1"
        assert idea["state"] == "open"

        task = store._one("SELECT * FROM tasks WHERE id = ?", ("T1",))
        assert task is not None
        assert task["thread_id"] is None
        assert task["parent"] == "T0"
        assert task["role"] == "engineer"
        assert task["state"] == "idle"

    def test_purge_target_unrelated_rows_unchanged(self) -> None:
        """Unrelated rows pointing at a different chat are untouched."""
        store = _make_store()
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        target_tid = store.open_thread("atlas", "Target")
        other_tid = store.open_thread("atlas", "Other")
        now = store.now()

        # Insert rows pointing at the other chat
        store.conn.execute(
            "INSERT INTO routes (id, message_sha256, source, decision, thread_id, time) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("R1", "def456", "discord", "proceed", other_tid, now),
        )
        store.conn.execute(
            "INSERT INTO ideas (id, slug, thread_id, state, data_class, created, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("I1", "slug-2", other_tid, "open", "public", now, now),
        )
        store.conn.execute(
            "INSERT INTO tasks (id, parent, role, state, time_box, tokens_used, usd_used, "
            "thread_id, session_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("T1", "T0", "engineer", "idle", None, 0, 0.0, other_tid, None),
        )

        shelf.delete(target_tid)
        store.conn.execute(LATER_SCHEMA)

        shelf.purge(target_tid)

        route = store._one("SELECT * FROM routes WHERE id = ?", ("R1",))
        assert route is not None
        assert route["thread_id"] == other_tid

        idea = store._one("SELECT * FROM ideas WHERE id = ?", ("I1",))
        assert idea is not None
        assert idea["thread_id"] == other_tid

        task = store._one("SELECT * FROM tasks WHERE id = ?", ("T1",))
        assert task is not None
        assert task["thread_id"] == other_tid

    def test_purge_target_foreign_key_check_empty(self) -> None:
        """PRAGMA foreign_key_check is empty after purge."""
        store = _make_store()
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Target")
        now = store.now()

        store.conn.execute(
            "INSERT INTO routes (id, message_sha256, source, decision, thread_id, time) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("R1", "abc123", "web_chat", "proceed", tid, now),
        )
        store.conn.execute(
            "INSERT INTO ideas (id, slug, thread_id, state, data_class, created, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("I1", "slug-1", tid, "open", "public", now, now),
        )
        store.conn.execute(
            "INSERT INTO tasks (id, parent, role, state, time_box, tokens_used, usd_used, "
            "thread_id, session_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("T1", "T0", "engineer", "idle", None, 0, 0.0, tid, None),
        )

        shelf.delete(tid)
        store.conn.execute(LATER_SCHEMA)

        shelf.purge(tid)

        fk_errors = store._rows("PRAGMA foreign_key_check")
        assert fk_errors == []

    def test_purge_target_no_target_after_purge(self) -> None:
        """After purge, the target thread has no rows in any linked table."""
        store = _make_store()
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Target")
        now = store.now()

        store.conn.execute(
            "INSERT INTO routes (id, message_sha256, source, decision, thread_id, time) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("R1", "abc123", "web_chat", "proceed", tid, now),
        )
        store.conn.execute(
            "INSERT INTO ideas (id, slug, thread_id, state, data_class, created, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("I1", "slug-1", tid, "open", "public", now, now),
        )
        store.conn.execute(
            "INSERT INTO tasks (id, parent, role, state, time_box, tokens_used, usd_used, "
            "thread_id, session_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("T1", "T0", "engineer", "idle", None, 0, 0.0, tid, None),
        )

        shelf.delete(tid)
        store.conn.execute(LATER_SCHEMA)

        shelf.purge(tid)

        routes = store._rows("SELECT * FROM routes WHERE thread_id = ?", (tid,))
        assert routes == []

        ideas = store._rows("SELECT * FROM ideas WHERE thread_id = ?", (tid,))
        assert ideas == []

        tasks = store._rows("SELECT * FROM tasks WHERE thread_id = ?", (tid,))
        assert tasks == []

    def test_purge_target_child_still_exists(self) -> None:
        """Child chat still exists after purging target."""
        store = _make_store()
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        target_tid = store.open_thread("atlas", "Target")
        child_tid = store.open_thread("atlas", "Child", parent_thread=target_tid)

        shelf.delete(target_tid)
        store.conn.execute(LATER_SCHEMA)

        shelf.purge(target_tid)

        child = store.thread(child_tid)
        assert child is not None
        assert child["id"] == child_tid
        assert child["title"] == "Child"
        assert child["kind"] == "conversation"

    def test_purge_preserves_all_other_values(self) -> None:
        """All other values in work rows are identical after purge."""
        store = _make_store()
        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        tid = store.open_thread("atlas", "Target")
        now = store.now()

        store.conn.execute(
            "INSERT INTO routes (id, message_sha256, source, decision, confidence, "
            "thread_id, time) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("R1", "sha256val", "guide", "reject", 0.95, tid, now),
        )

        shelf.delete(tid)
        store.conn.execute(LATER_SCHEMA)

        shelf.purge(tid)

        route = store._one("SELECT * FROM routes WHERE id = ?", ("R1",))
        assert route["message_sha256"] == "sha256val"
        assert route["source"] == "guide"
        assert route["decision"] == "reject"
        assert route["confidence"] == 0.95
        assert route["time"] == now
        assert route["thread_id"] is None
