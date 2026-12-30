"""Tests for deleted chats being out of the search (spec 15.9.4; decision 272).

Tests ``MemoryOps`` with in-memory databases, a ``hidden`` callable, and the
``reindex`` / ``unindex`` / ``_search`` / ``_titles`` / ``_owner_message``
behaviours added in this task.
"""

import sqlite3
import threading
from typing import Any

from aiplatform.history.index import HistoryIndex
from aiplatform.personal.memory import MemoryStore
from aiplatform.personal.store import migrate
from aiplatform.pipeline_engine.memory_ops import MemoryOpError, MemoryOps
from aiplatform.pipeline_engine.store import WorkStore


def _make_memory_ops() -> tuple[MemoryOps, WorkStore, MemoryStore, HistoryIndex]:
    """Build a MemoryOps with all in-memory databases."""
    store_conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    store = WorkStore(store_conn)

    memory_conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    migrate(memory_conn)
    memory_conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('owner', 'Owner', 'self')"
    )
    memory = MemoryStore(memory_conn)

    history_conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    history = HistoryIndex(history_conn)

    ops = MemoryOps(store, memory, history)
    return ops, store, memory, history


def _finish_turn(store: WorkStore, thread_id: str) -> None:
    """Mark the last turn of *thread_id* as done so indexing triggers."""
    turns = store.turns(thread_id)
    if turns:
        last = turns[-1]
        store.conn.execute("UPDATE turns SET state = 'done' WHERE id = ?", (last.id,))


def _index_thread(store: WorkStore, thread_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return the row and turns that would be indexed for *thread_id*."""
    thread = store.thread(thread_id)
    row = dict(thread) | {"summary": thread["outcome"]}
    turns = [{"id": t.id, "author": t.author, "text": t.text} for t in store.turns(thread["id"])]
    return row, turns


class TestDeletedChatSearch:
    """A finished turn is found by history.search; deletion removes it."""

    def test_search_finds_finished_turn(self) -> None:
        """A finished turn is found by history.search."""
        ops, _store, _memory, history = _make_memory_ops()

        tid = ops.store.open_thread("atlas", "Test thread")
        session = ops.store.lead_session(tid, "full", "web")
        ops.store.add_turn(session, None, "owner", "Hello world", state="done")
        _finish_turn(ops.store, tid)

        ops.reindex(tid)

        hits = history.search("Hello")
        assert len(hits) == 1
        assert hits[0].thread_id == tid

    def test_gone_and_unindex_removes_from_search(self) -> None:
        """After gone.add(id) and unindex(id) it isn't, and the index's entries
        and threads have no row of it.
        """
        ops, _store, _memory, history = _make_memory_ops()

        tid = ops.store.open_thread("atlas", "Test thread")
        session = ops.store.lead_session(tid, "full", "web")
        ops.store.add_turn(session, None, "owner", "Hello world", state="done")
        _finish_turn(ops.store, tid)

        ops.reindex(tid)

        gone = {tid}
        ops.hidden = gone.__contains__
        ops.unindex(tid)

        hits = history.search("Hello")
        assert len(hits) == 0

        # Check no rows in entries or threads
        entries = history.conn.execute(
            "SELECT thread_id FROM entries WHERE thread_id = ?", (tid,)
        ).fetchall()
        assert entries == []

        threads = history.conn.execute("SELECT id FROM threads WHERE id = ?", (tid,)).fetchall()
        assert threads == []

    def test_hidden_turn_not_indexed(self) -> None:
        """A turn that finishes in a hidden chat isn't indexed."""
        ops, _store, _memory, history = _make_memory_ops()

        tid = ops.store.open_thread("atlas", "Test thread")
        session = ops.store.lead_session(tid, "full", "web")
        ops.store.add_turn(session, None, "owner", "Hello world", state="done")
        _finish_turn(ops.store, tid)

        gone = {tid}
        ops.hidden = gone.__contains__
        ops.reindex(tid)

        hits = history.search("Hello")
        assert len(hits) == 0

    def test_hidden_without_unindex_not_in_hits(self) -> None:
        """A chat hidden without unindex isn't in the hits either."""
        ops, _store, _memory, history = _make_memory_ops()

        tid = ops.store.open_thread("atlas", "Test thread")
        session = ops.store.lead_session(tid, "full", "web")
        ops.store.add_turn(session, None, "owner", "Hello world", state="done")
        _finish_turn(ops.store, tid)

        ops.reindex(tid)

        gone = {tid}
        ops.hidden = gone.__contains__

        assert len(history.search("Hello")) == 1
        assert ops.ops()["history.search"]({"words": "Hello"})["hits"] == []
        gone.clear()
        assert len(ops.ops()["history.search"]({"words": "Hello"})["hits"]) == 1

    def test_gone_clear_and_reindex_brings_it_back(self) -> None:
        """gone.clear() and reindex(id) bring it back with its present title."""
        ops, _store, _memory, history = _make_memory_ops()

        tid = ops.store.open_thread("atlas", "Test thread")
        session = ops.store.lead_session(tid, "full", "web")
        ops.store.add_turn(session, None, "owner", "Hello world", state="done")
        _finish_turn(ops.store, tid)

        ops.reindex(tid)

        gone = {tid}
        ops.hidden = gone.__contains__
        ops.unindex(tid)

        gone.clear()
        ops.reindex(tid)

        hits = history.search("Hello")
        assert len(hits) == 1
        assert hits[0].thread_id == tid
        assert hits[0].title == "Test thread"

    def test_reindex_unindex_unknown_id_changes_nothing(self) -> None:
        """reindex and unindex of an unknown id change nothing."""
        ops, _store, _memory, history = _make_memory_ops()

        ops.unindex("nonexistent")
        ops.reindex("nonexistent")

        entries = history.conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        threads = history.conn.execute("SELECT COUNT(*) FROM threads").fetchone()[0]
        assert entries == 0
        assert threads == 0

    def test_temporary_chat_never_indexed(self) -> None:
        """A temporary chat is never indexed."""
        ops, _store, _memory, history = _make_memory_ops()

        tid = ops.store.open_thread("atlas", "Temp chat", temporary=True)
        session = ops.store.lead_session(tid, "full", "web")
        ops.store.add_turn(session, None, "owner", "Hello world", state="done")
        _finish_turn(ops.store, tid)

        ops.reindex(tid)

        entries = history.conn.execute(
            "SELECT COUNT(*) FROM entries WHERE thread_id = ?", (tid,)
        ).fetchone()[0]
        threads = history.conn.execute(
            "SELECT COUNT(*) FROM threads WHERE id = ?", (tid,)
        ).fetchone()[0]
        assert entries == 0
        assert threads == 0

    def test_deletion_in_the_middle(self) -> None:
        """A deletion from another thread while the chat is being indexed waits, then removes it."""
        ops, _store, _memory, history = _make_memory_ops()

        tid = ops.store.open_thread("atlas", "Test thread")
        session = ops.store.lead_session(tid, "full", "web")
        ops.store.add_turn(session, None, "owner", "Hello world", state="done")
        _finish_turn(ops.store, tid)

        gone = set()
        ops.hidden = gone.__contains__

        original_turns = ops.store.turns

        def delete() -> None:
            gone.add(tid)
            ops.unindex(tid)

        deletion = threading.Thread(target=delete)

        def patched_turns(thread_id: str) -> list[Any]:
            result = original_turns(thread_id)
            deletion.start()
            deletion.join(timeout=0.2)
            assert deletion.is_alive(), "the deletion has to wait until the index is written"
            return result

        ops.store.turns = patched_turns

        ops.reindex(tid)

        ops.store.turns = original_turns
        deletion.join(timeout=5)

        entries = history.conn.execute(
            "SELECT COUNT(*) FROM entries WHERE thread_id = ?", (tid,)
        ).fetchone()[0]
        threads = history.conn.execute(
            "SELECT COUNT(*) FROM threads WHERE id = ?", (tid,)
        ).fetchone()[0]
        assert entries == 0
        assert threads == 0

    def test_a_chat_that_is_gone_leaves_the_search(self) -> None:
        """Indexing a chat whose thread no longer exists removes what was left of it."""
        ops, _store, _memory, history = _make_memory_ops()
        thread = {"id": "TH-OLD", "title": "Old", "lead": "atlas", "created": "2026-01-01",
                  "last_activity": "2026-01-01", "state": "done", "outcome": None}  # fmt: skip
        history.index_thread(thread, [{"id": "t", "author": "owner", "text": "Hello"}])
        assert len(history.search("Hello")) == 1
        ops.reindex("TH-OLD")
        assert history.search("Hello") == []

    def test_note_stays_after_chat_hidden(self) -> None:
        """A note saved from a chat stays in memory.list after the chat is
        hidden, and threads no longer names the chat.
        """
        ops, _store, memory, _history = _make_memory_ops()

        tid = ops.store.open_thread("atlas", "Test thread")
        session = ops.store.lead_session(tid, "full", "web")
        ops.store.add_turn(session, None, "owner", "Hello world", state="done")
        _finish_turn(ops.store, tid)
        ops.reindex(tid)

        item = memory.save(
            "Hello world",
            scope="owner",
            kind="fact",
            source="owner_said",
            principal="owner",
            actor="lead:atlas",
            thread_id=tid,
        )

        # Before hiding, threads includes the chat
        list_result = ops._list({})
        assert tid in list_result["threads"]

        # Hide the chat
        gone = {tid}
        ops.hidden = gone.__contains__
        ops.unindex(tid)

        # Note still in items
        list_result = ops._list({})
        assert any(i["id"] == item for i in list_result["items"])

        # But threads no longer names the chat
        assert tid not in list_result["threads"]

    def test_save_from_hidden_chat_refused(self) -> None:
        """memory.save from a hidden chat is refused with 'That conversation
        isn't there.'
        """
        ops, _store, _memory, _history = _make_memory_ops()

        tid = ops.store.open_thread("atlas", "Test thread")
        session = ops.store.lead_session(tid, "full", "web")
        ops.store.add_turn(session, None, "owner", "Hello world", state="done")
        _finish_turn(ops.store, tid)

        gone = {tid}
        ops.hidden = gone.__contains__

        try:
            ops._owner_message({"lead": "atlas", "thread": tid, "message": "msg1"})
            raise AssertionError("Should have raised")
        except MemoryOpError as exc:
            assert "That conversation isn't there." in str(exc)

    def test_secure_delete_removes_word_from_file_bytes(self) -> None:
        """With a file database, a word that was indexed and removed isn't in
        the file's bytes.
        """
        import os
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
            history = HistoryIndex(conn)

            # Index a thread
            thread = {
                "id": "t1",
                "title": "Test",
                "lead": "atlas",
                "state": "done",
                "created": "2026-01-01T00:00:00",
                "last_activity": "2026-01-01T00:01:00",
                "outcome": "done",
            }
            turns = [{"id": "t1", "author": "owner", "text": "secret word here"}]
            history.index_thread(thread, turns)

            # Verify word is indexed
            hits = history.search("secret")
            assert len(hits) == 1

            # Remove the thread
            history.remove("t1")

            # Read the raw file bytes and verify the word isn't there
            with open(db_path, "rb") as f:
                raw = f.read()

            # The word "secret" should not appear in the raw bytes
            # because secure_delete was enabled
            assert b"secret" not in raw
        finally:
            os.unlink(db_path)
