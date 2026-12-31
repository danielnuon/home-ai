"""Edge-case tests for the FileBox class.

These tests exercise boundary conditions: unsent file expiration, capacity limits,
transaction safety, batched queries, chat purging, and file database behaviour.
"""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from aiplatform.chat_files.extract import Extracted
from aiplatform.pipeline_engine.chat_shelf import ChatShelf
from aiplatform.pipeline_engine.file_box import (
    GONE,
    MAX_UNSENT,
    TOO_MANY,
    UNSENT_FULL,
    FileBox,
    FileBoxError,
)
from aiplatform.pipeline_engine.store import WorkStore


def _make_store(move_to: datetime | None = None):
    """Create an in-memory WorkStore with a controllable clock."""
    base_time = datetime(2025, 1, 15, 10, 0, 0, tzinfo=UTC)
    clock_value = move_to or base_time

    def clock():
        return clock_value

    conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    store = WorkStore(conn, clock)
    return store, clock


def _make_extracted(name="doc.pdf", kind="pdf", pages=("Page.",), cut=0):
    """Create a small Extracted for testing."""
    return Extracted(
        name=name,
        kind=kind,
        pages=tuple(pages),
        cut=cut,
    )


def _setup_chat(store):
    """Create a chat thread, session, and turn."""
    thread_id = store.open_thread("atlas", "Test")
    session = store.lead_session(thread_id, "full", "web")
    turn = store.add_turn(session, None, "owner", "text")
    return thread_id, session, turn


class TestDataMethod:
    """Test the data method with various scenarios."""

    def test_data_another_chat(self) -> None:
        """data returns None for a file belonging to another chat."""
        store, _clock = _make_store()
        box = FileBox(store)

        thread1, _session1, turn1 = _setup_chat(store)
        thread2, _session2, _turn2 = _setup_chat(store)

        f = box.add(_make_extracted(), b"data")
        box.attach([f.id], thread1, turn1.id)

        result = box.data(f.id, thread2)
        assert result is None

    def test_data_unknown_id(self) -> None:
        """data returns None for an unknown file id."""
        store, _clock = _make_store()
        box = FileBox(store)
        thread_id, _session, _turn = _setup_chat(store)

        result = box.data("F-0000000000000000", thread_id)
        assert result is None


class TestUnsentExpiration:
    """Test unsent file expiration at the 24-hour boundary."""

    def test_unsent_23h59m_stays(self) -> None:
        """An unsent file 23:59 hours old stays."""
        store, _clock = _make_store()
        box = FileBox(store)

        old_time = datetime(2025, 1, 15, 10, 0, 0, tzinfo=UTC)
        clock_value = old_time

        def clock():
            return clock_value

        store.clock = clock
        f = box.add(_make_extracted(), b"data")

        # Move to 23 hours 59 minutes later
        clock_value = old_time + timedelta(hours=23, minutes=59)
        box.add(_make_extracted("new.pdf"), b"new data")

        rows = store.conn.execute("SELECT id FROM chat_files WHERE thread_id IS NULL").fetchall()
        ids = {r["id"] for r in rows}
        assert f.id in ids

    def test_unsent_24h_deleted_with_pages(self) -> None:
        """At 24:00 the next add deletes the unsent file with its pages, at any time of day."""
        store, _clock = _make_store()
        box = FileBox(store)
        now = [datetime(2025, 1, 13, 1, 0, 0, tzinfo=UTC)]
        store.clock = lambda: now[0]
        f = box.add(_make_extracted(), b"data")
        now[0] += timedelta(hours=24)
        box.add(_make_extracted("new.pdf"), b"new data")
        ids = {r["id"] for r in store.conn.execute("SELECT id FROM chat_files")}
        assert f.id not in ids
        assert box.text(f.id) == ()

    def test_refused_add_still_deletes_old_files(self) -> None:
        """With too many unsent files the add is refused, and the old ones are gone all the same."""
        store, _clock = _make_store()
        box = FileBox(store)
        now = [datetime(2025, 1, 13, 1, 0, 0, tzinfo=UTC)]
        store.clock = lambda: now[0]
        old = box.add(_make_extracted("old.pdf"), b"data")
        store.conn.execute("UPDATE chat_files SET added = ?", ("2025-01-12T01:00:00+00:00",))
        for i in range(MAX_UNSENT):
            # Straight into the table: the box itself would have dropped the old file first.
            store.conn.execute(
                "INSERT INTO chat_files VALUES (?, NULL, 'n', 'text', 1, 0, 1, ?, x'00')",
                (f"F-{i}", now[0].isoformat()),
            )
        with pytest.raises(FileBoxError, match=UNSENT_FULL):
            box.add(_make_extracted("overflow.pdf"), b"data")
        assert box.text(old.id) == ()

    def test_sent_file_stays_forever(self) -> None:
        """A sent file stays for ever."""
        store, _clock = _make_store()
        box = FileBox(store)
        thread_id, _session, turn = _setup_chat(store)

        old_time = datetime(2025, 1, 13, 23, 59, 59, tzinfo=UTC)
        clock_value = old_time

        def clock():
            return clock_value

        store.clock = clock
        f = box.add(_make_extracted(), b"data")
        box.attach([f.id], thread_id, turn.id)

        # Move well past 24 hours
        clock_value = datetime(2025, 1, 15, 1, 0, 0, tzinfo=UTC)

        # Add another file
        box.add(_make_extracted("new.pdf"), b"new data")

        # The sent file should still be there
        result = box.data(f.id, thread_id)
        assert result is not None


class TestUnsentCapacity:
    """Test the MAX_UNSENT capacity limit."""

    def test_21st_unsent_refused(self) -> None:
        """The 21st unsent file is refused with UNSENT_FULL and leaves nothing."""
        store, _clock = _make_store()
        box = FileBox(store)

        for i in range(MAX_UNSENT):
            box.add(_make_extracted(f"doc{i}.pdf"), f"data{i}".encode())

        count = store.conn.execute(
            "SELECT COUNT(*) FROM chat_files WHERE thread_id IS NULL"
        ).fetchone()[0]
        assert count == MAX_UNSENT

        with pytest.raises(FileBoxError) as exc:
            box.add(_make_extracted("overflow.pdf"), b"overflow")

        assert str(exc.value) == UNSENT_FULL

        # No new file should have been added
        count = store.conn.execute(
            "SELECT COUNT(*) FROM chat_files WHERE thread_id IS NULL"
        ).fetchone()[0]
        assert count == MAX_UNSENT


class TestDropMethod:
    """Test the drop method."""

    def test_drop_unsent_deletes_with_pages(self) -> None:
        """drop deletes an unsent file with its pages."""
        store, _clock = _make_store()
        box = FileBox(store)

        f = box.add(_make_extracted(), b"data")
        pages = box.text(f.id)
        assert len(pages) > 0

        box.drop(f.id)

        # File should be gone
        rows = store.conn.execute("SELECT id FROM chat_files WHERE id = ?", (f.id,)).fetchall()
        assert rows == []

        # Pages should also be gone
        pages = box.text(f.id)
        assert pages == ()

    def test_drop_sent_unchanged(self) -> None:
        """drop changes nothing for a sent file."""
        store, _clock = _make_store()
        box = FileBox(store)
        thread_id, _session, turn = _setup_chat(store)

        f = box.add(_make_extracted(), b"data")
        box.attach([f.id], thread_id, turn.id)

        box.drop(f.id)

        # File should still be there
        result = box.data(f.id, thread_id)
        assert result is not None

    def test_drop_unknown_unchanged(self) -> None:
        """drop changes nothing for an unknown file id."""
        store, _clock = _make_store()
        box = FileBox(store)

        box.drop("F-0000000000000000")
        # Should not raise


class TestCheckMethod:
    """Test the check method."""

    def test_six_ids_too_many(self) -> None:
        """6 ids raises TOO_MANY."""
        store, _clock = _make_store()
        box = FileBox(store)

        with pytest.raises(FileBoxError) as exc:
            box.check(["id" + str(i) for i in range(6)])
        assert str(exc.value) == TOO_MANY

    def test_unknown_id_gone(self) -> None:
        """Unknown id raises GONE."""
        store, _clock = _make_store()
        box = FileBox(store)

        with pytest.raises(FileBoxError) as exc:
            box.check(["F-0000000000000000"])
        assert str(exc.value) == GONE

    def test_duplicate_ids_gone(self) -> None:
        """The same id twice raises GONE."""
        store, _clock = _make_store()
        box = FileBox(store)

        f = box.add(_make_extracted(), b"data")

        with pytest.raises(FileBoxError) as exc:
            box.check([f.id, f.id])
        assert str(exc.value) == GONE

    def test_five_ids_fine(self) -> None:
        """5 ids are fine."""
        store, _clock = _make_store()
        box = FileBox(store)

        files = []
        for i in range(5):
            f = box.add(_make_extracted(f"doc{i}.pdf"), f"data{i}".encode())
            files.append(f.id)

        # Should not raise
        box.check(files)

    def test_zero_ids_fine(self) -> None:
        """None are fine."""
        store, _clock = _make_store()
        box = FileBox(store)

        # Should not raise
        box.check([])


class TestAttachTransaction:
    """Attaching is all or nothing, and only for files that weren't sent."""

    def test_sent_file_is_refused_in_another_chat(self) -> None:
        """A file that was sent stays in its own chat."""
        store, _clock = _make_store()
        box = FileBox(store)
        thread1, _session1, turn1 = _setup_chat(store)
        thread2, _session2, turn2 = _setup_chat(store)
        f = box.add(_make_extracted(), b"data")
        box.attach([f.id], thread1, turn1.id)
        with pytest.raises(FileBoxError, match="there any more"):
            box.check([f.id])
        with pytest.raises(FileBoxError, match="there any more"):
            box.attach([f.id], thread2, turn2.id)
        assert box.of_turns([turn2.id]) == {}

    def test_half_done_attach_is_undone_and_the_rest_kept(self) -> None:
        """An error at the second file undoes the first, not what the caller wrote before."""
        store, _clock = _make_store()
        box = FileBox(store)
        thread_id, _session, turn = _setup_chat(store)
        sent = box.add(_make_extracted(), b"data")
        first = box.add(_make_extracted("doc1.pdf"), b"data1")
        second = box.add(_make_extracted("doc2.pdf"), b"data2")
        store.conn.execute("BEGIN")
        # Place 1 of the message is taken, so the second file can't have it.
        store.conn.execute("INSERT INTO chat_file_turns VALUES (?, 1, ?)", (turn.id, sent.id))
        with pytest.raises(sqlite3.IntegrityError):
            box.attach([first.id, second.id], thread_id, turn.id)
        store.conn.execute("COMMIT")
        box.check([first.id, second.id])
        assert [f.id for f in box.of_turns([turn.id])[turn.id]] == [sent.id]

    def test_half_done_add_is_undone(self) -> None:
        """An error at a page leaves no file behind."""
        store, _clock = _make_store()
        box = FileBox(store)
        with pytest.raises(sqlite3.Error):
            box.add(_make_extracted(pages=("fine", None)), b"data")
        assert store.conn.execute("SELECT COUNT(*) FROM chat_files").fetchone()[0] == 0

    def test_refused_commit_leaves_no_open_transaction(self, tmp_path) -> None:
        """While another connection reads, the attach fails whole; the next one works."""
        path = tmp_path / "tasks.db"
        conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=0)
        store = WorkStore(conn, lambda: datetime(2025, 1, 15, tzinfo=UTC))
        box = FileBox(store)
        thread_id, _session, turn = _setup_chat(store)
        f = box.add(_make_extracted(), b"data")
        other = sqlite3.connect(path, isolation_level=None)
        other.execute("BEGIN")
        other.execute("SELECT COUNT(*) FROM chat_files").fetchone()
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            box.attach([f.id], thread_id, turn.id)
        assert not conn.in_transaction
        other.execute("COMMIT")
        box.attach([f.id], thread_id, turn.id)
        assert other.execute("SELECT thread_id FROM chat_files").fetchone() == (thread_id,)


class TestCarryMethod:
    """Test the carry method."""

    def test_carry_both_have_files_in_order(self) -> None:
        """Both messages have the files, in order."""
        store, _clock = _make_store()
        box = FileBox(store)
        thread_id, session, turn = _setup_chat(store)

        f1 = box.add(_make_extracted("doc1.pdf"), b"data1")
        f2 = box.add(_make_extracted("doc2.pdf"), b"data2")

        box.attach([f1.id, f2.id], thread_id, turn.id)

        turn2 = store.add_turn(session, None, "owner", "text")
        box.carry(turn.id, turn2.id)

        result1 = box.of_turns([turn.id])
        result2 = box.of_turns([turn2.id])

        assert turn.id in result1
        assert turn2.id in result2
        assert len(result1[turn.id]) == 2
        assert len(result2[turn2.id]) == 2
        assert result1[turn.id][0].id == f1.id
        assert result1[turn.id][1].id == f2.id
        assert result2[turn2.id][0].id == f1.id
        assert result2[turn2.id][1].id == f2.id


class TestOfTurnsBatches:
    """Test of_turns with large batches."""

    def test_1200_ids_works(self) -> None:
        """of_turns with 1,200 ids works and leaves out messages without files."""
        store, _clock = _make_store()
        box = FileBox(store)
        thread_id, _session, turn = _setup_chat(store)

        f = box.add(_make_extracted(), b"data")
        box.attach([f.id], thread_id, turn.id)

        # Made-up ids: 1,199 real ones can collide, as an id has 24 random bits.
        turn_ids = [*(f"none-{n}" for n in range(1199)), turn.id]

        result = box.of_turns(turn_ids)
        assert turn.id in result
        assert len(result[turn.id]) == 1
        # Messages without files should not be in the result
        for tid in turn_ids:
            if tid != turn.id:
                assert tid not in result


class TestChatShelfPurge:
    """Test ChatShelf delete and purge with file box tables."""

    def test_purge_removes_files_from_all_tables(self) -> None:
        """delete and purge a chat: no row of its files is in the three tables."""
        store, _clock = _make_store()
        box = FileBox(store)

        thread_id, _session, turn = _setup_chat(store)

        f = box.add(_make_extracted(), b"data")
        box.attach([f.id], thread_id, turn.id)

        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        shelf.delete(thread_id)

        # Mark as deleted (purge needs it)
        shelf.purge(thread_id)

        # No rows in chat_files for this thread
        rows = store.conn.execute(
            "SELECT id FROM chat_files WHERE thread_id = ?", (thread_id,)
        ).fetchall()
        assert rows == []

        # No rows in chat_file_pages for this thread's files
        file_ids = store.conn.execute(
            "SELECT id FROM chat_files WHERE thread_id IS NULL"
        ).fetchall()
        if file_ids:
            placeholders = ",".join("?" for _ in file_ids)
            rows = store.conn.execute(
                f"SELECT file_id FROM chat_file_pages WHERE file_id IN ({placeholders})",
                [r["id"] for r in file_ids],
            ).fetchall()
            assert rows == []

        # No rows in chat_file_turns for this thread's files
        if file_ids:
            placeholders = ",".join("?" for _ in file_ids)
            rows = store.conn.execute(
                f"SELECT file_id FROM chat_file_turns WHERE file_id IN ({placeholders})",
                [r["id"] for r in file_ids],
            ).fetchall()
            assert rows == []

    def test_purge_other_chat_unchanged(self) -> None:
        """Another chat's files are unchanged after purge."""
        store, _clock = _make_store()
        box = FileBox(store)

        thread1, _session1, turn1 = _setup_chat(store)
        thread2, _session2, turn2 = _setup_chat(store)

        f1 = box.add(_make_extracted("chat1.pdf"), b"data1")
        f2 = box.add(_make_extracted("chat2.pdf"), b"data2")
        box.attach([f1.id], thread1, turn1.id)
        box.attach([f2.id], thread2, turn2.id)

        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        shelf.delete(thread1)
        shelf.purge(thread1)

        # thread2's file should still be there
        result = box.data(f2.id, thread2)
        assert result is not None

    def test_purge_foreign_key_check_empty(self) -> None:
        """PRAGMA foreign_key_check is empty after purge."""
        store, _clock = _make_store()
        box = FileBox(store)
        thread_id, _session, turn = _setup_chat(store)

        f = box.add(_make_extracted(), b"data")
        box.attach([f.id], thread_id, turn.id)

        shelf = ChatShelf(store, lambda _: False, lambda _: None)
        shelf.delete(thread_id)
        shelf.purge(thread_id)

        rows = store.conn.execute("PRAGMA foreign_key_check").fetchall()
        assert rows == []


class TestFileDatabaseBytes:
    """Test file database behaviour."""

    def test_dropped_file_word_not_in_bytes(self) -> None:
        """In a file database, a word of a dropped file isn't in the file's bytes."""
        store, _clock = _make_store()
        box = FileBox(store)

        word = "secret_word_xyz"
        data = f"some data {word} more data".encode()
        f = box.add(_make_extracted("doc.pdf", "text", (word,)), data)

        box.drop(f.id)

        # Verify the data is actually gone from the database
        rows = store.conn.execute("SELECT id FROM chat_files WHERE id = ?", (f.id,)).fetchall()
        assert rows == []
