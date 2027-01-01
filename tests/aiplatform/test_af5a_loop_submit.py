"""Tests for LeadLoop.submit with file attachments (af5a-loop-submit).

These tests exercise the submit method's handling of files: attaching files
sent with a message, carrying files from a replaced message, error cases
with unknown or already-sent files, concurrent access from two threads,
and normal operation when loop.files is None.
"""

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from aiplatform.chat_files.extract import Extracted
from aiplatform.pipeline_engine.endpoints import Callers
from aiplatform.pipeline_engine.file_box import GONE, FileBox, FileBoxError
from aiplatform.pipeline_engine.lead_files import LeadFiles
from aiplatform.pipeline_engine.lead_loop import TurnRequest
from aiplatform.pipeline_engine.model import StandInModel
from aiplatform.pipeline_engine.standin import StandInEngine, StandInOptions
from aiplatform.pipeline_engine.standin import build_standin as build

UID = 0
ADAPTER = 1
OWNER = "123456789012345678"
ASSISTANT = "1001"


def _make_store():
    """Create an in-memory WorkStore with a controllable clock."""
    base_time = datetime(2025, 1, 15, 10, 0, 0, tzinfo=UTC)
    clock_value = base_time

    def clock():
        return clock_value

    conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    store = type("WorkStore", (), {})()
    store.conn = conn
    store.lock = threading.RLock()
    store._clock = clock
    return store, clock


def _create_schema(conn):
    """Create all tables from the file box schema."""
    from aiplatform.pipeline_engine.file_box import SCHEMA

    conn.executescript(SCHEMA)


def _make_extracted(name="a.txt", kind="text", pages=None, cut=0):
    """Create a small Extracted for testing."""
    if pages is None:
        pages = ("Some text.",)
    return Extracted(
        name=name,
        kind=kind,
        pages=tuple(pages),
        cut=cut,
    )


def _make_engine():
    """Build a StandInEngine with a scripted model."""
    callers = Callers(brain=frozenset({UID}), adapter=frozenset({ADAPTER}))
    opts = StandInOptions(
        callers=callers,
        words=StandInModel(),
    )
    return build(opts)


def chat(e: StandInEngine, text: str, thread: str | None = None) -> str:
    """Send a web message, wait for the reply, and return the thread id."""
    request = {"op": "chat.send", "lead": "atlas", "text": text}
    if thread:
        request["thread"] = thread
    answer = e.endpoints.handle(UID, request)
    assert answer["ok"], answer
    _wait_idle(e, answer["thread_id"])
    return str(answer["thread_id"])


def _wait_idle(e: StandInEngine, thread_id: str) -> None:
    """Wait until no reply is being written in the thread."""
    import time

    deadline = time.monotonic() + 5
    while e.loop.busy(thread_id) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not e.loop.busy(thread_id)


class TestSubmitWithFiles:
    """Test LeadLoop.submit with file attachments."""

    def setup_method(self) -> None:
        """Set up a StandInEngine with files enabled."""
        self.engine = _make_engine()
        self.box = FileBox(self.engine.store)
        self.ask = "test-ask"
        self.engine.loop.files = LeadFiles(self.box, self.ask)

        # Add a file to the box
        self.file = self.box.add(
            Extracted("a.txt", "text", ("made-up words",), False), b"made-up words"
        )
        self.file_id = self.file.id

    def test_owner_turn_has_file(self) -> None:
        """The Owner's turn has the file when submitted with files."""
        thread_id = chat(self.engine, "hello")
        # Send a message with the file
        request = TurnRequest(
            thread_id=thread_id,
            text="with file",
            files=(self.file_id,),
        )
        owner, _reply, future = self.engine.loop.submit(request)
        future.result()

        # Check the file is attached to the owner turn
        files_of_turn = self.engine.loop.files.box.of_turns([owner.id])
        assert owner.id in files_of_turn
        assert len(files_of_turn[owner.id]) == 1
        assert files_of_turn[owner.id][0].name == "a.txt"

    def test_files_from_carries_file(self) -> None:
        """A message with files_from has the file too."""
        thread_id = chat(self.engine, "hello")
        # First message with file
        request1 = TurnRequest(
            thread_id=thread_id,
            text="original",
            files=(self.file_id,),
        )
        owner1, _reply1, future1 = self.engine.loop.submit(request1)
        future1.result()

        # Second message replacing the first with files_from
        request2 = TurnRequest(
            thread_id=thread_id,
            text="replacement",
            files_from=owner1.id,
        )
        owner2, _reply2, future2 = self.engine.loop.submit(request2)
        future2.result()

        # Check the file is carried to the new owner turn
        files_of_turn = self.engine.loop.files.box.of_turns([owner2.id])
        assert owner2.id in files_of_turn
        assert len(files_of_turn[owner2.id]) == 1
        assert files_of_turn[owner2.id][0].name == "a.txt"

    def test_unknown_file_raises_filebox_error(self) -> None:
        """An unknown file raises FileBoxError, no turn added."""
        thread_id = chat(self.engine, "hello")
        request = TurnRequest(
            thread_id=thread_id,
            text="with unknown file",
            files=("F-unknown",),
        )
        with pytest.raises(FileBoxError):
            self.engine.loop.submit(request)
        # No new turn should have been added
        thread = self.engine.store.thread(thread_id)
        assert thread is not None
        # Verify no new file attachment
        head = self.engine.store.thread(thread_id)["head_turn"]
        files_of_turn = self.engine.loop.files.box.of_turns([head])
        assert len(files_of_turn.get(head, [])) == 0

    def test_already_sent_file_raises_filebox_error(self) -> None:
        """An already-sent file raises FileBoxError."""
        thread_id = chat(self.engine, "hello")
        # Attach the file to a turn first
        head_turn = self.engine.store.thread(thread_id)["head_turn"]
        self.engine.loop.files.box.attach(
            [self.file_id],
            thread_id,
            head_turn,
        )
        request = TurnRequest(
            thread_id=thread_id,
            text="with sent file",
            files=(self.file_id,),
        )
        with pytest.raises(FileBoxError):
            self.engine.loop.submit(request)

    def test_loop_files_none_raises_filebox_error(self) -> None:
        """When loop.files is None, submitting with files raises FileBoxError."""
        engine = _make_engine()
        box = FileBox(engine.store)
        file_obj = box.add(Extracted("b.txt", "text", ("other words",), False), b"other words")
        thread_id = chat(engine, "hello")
        request = TurnRequest(
            thread_id=thread_id,
            text="with file but no files enabled",
            files=(file_obj.id,),
        )
        with pytest.raises(FileBoxError, match=GONE):
            engine.loop.submit(request)
        # No turn should have been added

    def test_loop_files_none_no_files_works(self) -> None:
        """A message without files works with loop.files None."""
        engine = _make_engine()
        thread_id = chat(engine, "hello")
        # Submit without files - should work fine
        request = TurnRequest(
            thread_id=thread_id,
            text="no files here",
        )
        owner, reply, future = engine.loop.submit(request)
        future.result()
        assert owner is not None
        assert reply is not None

    def test_two_threads_same_file_one_works(self) -> None:
        """Two threads submit the same file at once: exactly one works."""
        thread1 = chat(self.engine, "thread 1")
        thread2 = chat(self.engine, "thread 2")

        errors = []
        results = []
        successful_owner = [None]  # Use list for mutability in closure

        def submit_to_thread(tid: str) -> None:
            try:
                request = TurnRequest(
                    thread_id=tid,
                    text="concurrent",
                    files=(self.file_id,),
                )
                owner, _reply, future = self.engine.loop.submit(request)
                future.result()
                results.append((tid, owner.id))
                if len(results) == 1:
                    successful_owner[0] = owner.id
            except FileBoxError as exc:
                errors.append((tid, str(exc)))

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(submit_to_thread, thread1)
            f2 = pool.submit(submit_to_thread, thread2)
            f1.result()
            f2.result()

        # Exactly one should succeed
        assert len(results) == 1
        assert len(errors) == 1
        # The successful one has the file
        _successful_tid, owner_id = results[0]
        files_of_turn = self.engine.loop.files.box.of_turns([owner_id])
        assert owner_id in files_of_turn
        assert len(files_of_turn[owner_id]) == 1
        assert files_of_turn[owner_id][0].name == "a.txt"
        # The failed one should not have a new turn with the file
        failed_tid = errors[0][0]
        head = self.engine.store.thread(failed_tid)["head_turn"]
        files_of_turn = self.engine.loop.files.box.of_turns([head])
        assert len(files_of_turn.get(head, [])) == 0
