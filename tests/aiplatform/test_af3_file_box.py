"""Tests for the FileBox class.

These tests exercise the core file box operations: adding files, attaching them
to turns, carrying files between turns, reading back file info and text,
and error handling for unknown files.
"""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.chat_files.extract import Extracted
from aiplatform.pipeline_engine.file_box import GONE, FileBox, FileBoxError
from aiplatform.pipeline_engine.store import WorkStore


def _make_store():
    """Create an in-memory WorkStore with a controllable clock."""
    base_time = datetime(2025, 1, 15, 10, 0, 0, tzinfo=UTC)
    clock_value = base_time

    def clock():
        return clock_value

    conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    store = WorkStore(conn, clock)
    return store, clock


def _create_schema(conn):
    """Create all tables from the file box schema."""
    from aiplatform.pipeline_engine.file_box import SCHEMA

    conn.executescript(SCHEMA)


def _make_extracted(name="doc.pdf", kind="pdf", pages=None, cut=0):
    """Create a small Extracted for testing."""
    if pages is None:
        pages = ("First page text.", "Second page text.")
    return Extracted(
        name=name,
        kind=kind,
        pages=tuple(pages),
        cut=cut,
    )


class TestFileBox:
    """Test the FileBox class methods."""

    def setup_method(self) -> None:
        """Set up a FileBox with a fresh store and test data."""
        self.store, self.clock = _make_store()
        _create_schema(self.store.conn)
        self.box = FileBox(self.store)

        # Create a chat thread (returns thread id string)
        self.thread_id = self.store.open_thread("atlas", "Test")
        # Create a session
        self.session = self.store.lead_session(self.thread_id, "full", "web")
        # Create a turn (returns Turn object with .id)
        self.turn = self.store.add_turn(self.session, None, "owner", "text")

    def test_add_returns_file(self) -> None:
        """Adding a file returns a ChatFile with a generated id."""
        file = _make_extracted()
        data = b"file data"
        result = self.box.add(file, data)
        assert result.name == "doc.pdf"
        assert result.kind == "pdf"
        assert result.pages == 2
        assert result.id.startswith("F-")

    def test_add_unsent_has_no_thread(self) -> None:
        """An added file is unsent (thread_id is NULL) until attached."""
        file = _make_extracted()
        data = b"file data"
        self.box.add(file, data)
        row = self.store.conn.execute(
            "SELECT thread_id FROM chat_files WHERE name = ?", ("doc.pdf",)
        ).fetchone()
        assert row["thread_id"] is None

    def test_add_and_attach(self) -> None:
        """Add two files, attach them, read them back with of_turns."""
        file1 = _make_extracted("doc1.pdf", "pdf", ("Page 1 of doc1.",))
        file2 = _make_extracted("doc2.txt", "text", ("Page 1 of doc2.",))
        data1 = b"file data 1"
        data2 = b"file data 2"

        f1 = self.box.add(file1, data1)
        f2 = self.box.add(file2, data2)

        # Attach both files to the turn
        self.box.attach([f1.id, f2.id], self.thread_id, self.turn.id)

        # Read back files of the turn
        result = self.box.of_turns([self.turn.id])
        assert self.turn.id in result
        files = result[self.turn.id]
        assert len(files) == 2
        assert files[0].id == f1.id
        assert files[1].id == f2.id

    def test_text_returns_pages(self) -> None:
        """The text method returns page text for a file."""
        file = _make_extracted("doc.pdf", "pdf", ("Hello world.", "Goodbye."))
        data = b"file data"
        f = self.box.add(file, data)

        # Attach so it exists
        self.box.attach([f.id], self.thread_id, self.turn.id)

        text = self.box.text(f.id)
        assert text == ("Hello world.", "Goodbye.")

    def test_data_returns_file_and_bytes(self) -> None:
        """The data method returns the file and its bytes."""
        file = _make_extracted("doc.pdf", "pdf", ("Page.",))
        data = b"binary file content"
        f = self.box.add(file, data)

        self.box.attach([f.id], self.thread_id, self.turn.id)

        result = self.box.data(f.id, self.thread_id)
        assert result is not None
        chat_file, bytes_data = result
        assert chat_file.id == f.id
        assert bytes_data == data

    def test_attach_unknown_raises_gone(self) -> None:
        """Attach with an unknown file id raises FileBoxError(GONE)."""
        file = _make_extracted("doc.pdf", "pdf", ("Page.",))
        data = b"file data"
        f = self.box.add(file, data)

        # Attach the first file successfully
        self.box.attach([f.id], self.thread_id, self.turn.id)

        # Now try to attach a non-existent file
        with pytest.raises(FileBoxError) as exc_info:
            self.box.attach(["F-0000000000000000"], self.thread_id, self.turn.id)
        assert str(exc_info.value) == GONE

    def test_attach_unknown_first_still_unsent(self) -> None:
        """When attach fails with a second unknown id, the first is still unsent."""
        # Use fresh setup for this test
        store2, _ = _make_store()
        _create_schema(store2.conn)
        box2 = FileBox(store2)
        thread_id2 = store2.open_thread("atlas", "Test")
        session2 = store2.lead_session(thread_id2, "full", "web")
        turn2 = store2.add_turn(session2, None, "owner", "text")

        file = _make_extracted("doc.pdf", "pdf", ("Page.",))
        data = b"file data"
        f = box2.add(file, data)

        # Try to attach two files: one real, one unknown
        with pytest.raises(FileBoxError):
            box2.attach([f.id, "F-0000000000000000"], thread_id2, turn2.id)

        # The first file should still be unsent
        row = store2.conn.execute(
            "SELECT thread_id FROM chat_files WHERE id = ?", (f.id,)
        ).fetchone()
        assert row["thread_id"] is None

    def test_of_turns_batches(self) -> None:
        """of_turns handles more than 500 turn ids in batches."""
        # Add a file
        file = _make_extracted("doc.pdf", "pdf", ("Page.",))
        data = b"file data"
        f = self.box.add(file, data)
        self.box.attach([f.id], self.thread_id, self.turn.id)

        # Create many turns
        turn_ids = [self.turn.id]
        for _ in range(502):
            t = self.store.add_turn(self.session, None, "owner", "text")
            turn_ids.append(t.id)

        result = self.box.of_turns(turn_ids)
        assert self.turn.id in result
        assert len(result[self.turn.id]) == 1

    def test_text_unknown_file(self) -> None:
        """text returns empty tuple for unknown file id."""
        text = self.box.text("F-0000000000000000")
        assert text == ()

    def test_data_unknown_file(self) -> None:
        """data returns None for unknown file id."""
        result = self.box.data("F-0000000000000000", self.thread_id)
        assert result is None

    def test_carry(self) -> None:
        """carry copies files from one turn to another."""
        file = _make_extracted("doc.pdf", "pdf", ("Page.",))
        data = b"file data"
        f = self.box.add(file, data)

        # Attach to first turn
        self.box.attach([f.id], self.thread_id, self.turn.id)

        # Create a second turn
        turn2 = self.store.add_turn(self.session, None, "owner", "text")

        # Carry files from first turn to second
        self.box.carry(self.turn.id, turn2.id)

        # Both turns should have the file
        result1 = self.box.of_turns([self.turn.id])
        result2 = self.box.of_turns([turn2.id])
        assert self.turn.id in result1
        assert turn2.id in result2
        assert len(result1[self.turn.id]) == 1
        assert len(result2[turn2.id]) == 1
