"""The files of the engine's chats, kept in ``tasks.db`` (spec v2 section 21.1).

A file belongs to one chat and goes with it: when the chat is deleted for good, its files leave in
the same transaction. One that was picked and never sent belongs to no chat, and goes a day later.
The bytes are kept only so the Owner can open the file again; everything else uses the text.

Queue task af3 writes the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NoReturn

from aiplatform.chat_files.extract import Extracted
from aiplatform.pipeline_engine.store import WorkStore

MAX_FILES = 5
"""For one message."""
UNSENT_HOURS = 24
MAX_UNSENT = 20

TOO_MANY = "A message can have 5 files."
UNSENT_FULL = "Send or remove the files you picked first."
GONE = "One of the files isn't there any more. Attach it again."

SCHEMA = """
CREATE TABLE IF NOT EXISTS chat_files (
    id TEXT PRIMARY KEY,
    thread_id TEXT REFERENCES threads(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('pdf', 'text')),
    pages INTEGER NOT NULL,
    cut INTEGER NOT NULL CHECK (cut IN (0, 1)),
    size INTEGER NOT NULL,
    added TEXT NOT NULL,
    data BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_files_by_thread ON chat_files(thread_id);
CREATE TABLE IF NOT EXISTS chat_file_pages (
    file_id TEXT NOT NULL REFERENCES chat_files(id) ON DELETE CASCADE,
    page INTEGER NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (file_id, page)
);
CREATE TABLE IF NOT EXISTS chat_file_turns (
    turn_id TEXT NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
    place INTEGER NOT NULL,
    file_id TEXT NOT NULL REFERENCES chat_files(id) ON DELETE CASCADE,
    PRIMARY KEY (turn_id, place)
);
CREATE INDEX IF NOT EXISTS chat_file_turns_by_file ON chat_file_turns(file_id);
"""


class FileBoxError(ValueError):
    """A file operation that is refused; the message is safe to show."""


@dataclass(frozen=True)
class ChatFile:
    """One file, without its bytes or its text."""

    id: str
    name: str
    kind: str
    pages: int
    cut: bool
    size: int


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


class FileBox:
    """The files of every chat; safe to share between threads."""

    def __init__(self, store: WorkStore) -> None:
        """Use the store's connection, lock and clock, and create the tables.

        Args:
            store: The engine's ``tasks.db``.
        """
        self.store = store
        with store.lock:
            store.conn.execute("PRAGMA secure_delete = ON")
            for statement in filter(str.strip, SCHEMA.split(";")):
                store.conn.execute(statement)

    def add(self, file: Extracted, data: bytes) -> ChatFile:
        """Keep a file the Owner picked, before it is sent.

        First every unsent file added at least :data:`UNSENT_HOURS` hours ago is deleted.

        Args:
            file: Its checked text and name.
            data: Its bytes.

        Returns:
            The file, with a new id: ``F-`` and 16 random hexadecimal characters.

        Raises:
            FileBoxError: :data:`UNSENT_FULL`, with :data:`MAX_UNSENT` files unsent.
        """  # noqa: DOC502 raised by the body the queue task writes
        _ = (file, data)
        _not_written("af3-file-box")

    def drop(self, file_id: str) -> None:
        """Delete a file that wasn't sent. One that was sent, or an unknown id, stays as it is.

        Args:
            file_id: The file.
        """
        _ = file_id
        _not_written("af3-file-box")

    def check(self, file_ids: Sequence[str]) -> None:
        """Refuse files that can't be sent with one message.

        Args:
            file_ids: The files the Owner sends.

        Raises:
            FileBoxError: :data:`TOO_MANY` for more than :data:`MAX_FILES`; :data:`GONE` when one is
                unknown, sent already or named twice.
        """  # noqa: DOC502 raised by the body the queue task writes
        _ = file_ids
        _not_written("af3-file-box")

    def attach(self, file_ids: Sequence[str], thread_id: str, turn_id: str) -> None:
        """Give unsent files to a chat and to one of its messages, in this order.

        `check` first, then all of them or, on any error, none.

        Args:
            file_ids: The files.
            thread_id: The chat.
            turn_id: The Owner's message.
        """
        _ = (file_ids, thread_id, turn_id)
        _not_written("af3-file-box")

    def carry(self, from_turn: str, to_turn: str) -> None:
        """Give an edited message the files of the one it replaces. Both then have them.

        Args:
            from_turn: The message that was edited.
            to_turn: The new one, in the same chat.
        """
        _ = (from_turn, to_turn)
        _not_written("af3-file-box")

    def of_turns(self, turn_ids: Sequence[str]) -> dict[str, list[ChatFile]]:
        """The files of some messages.

        Args:
            turn_ids: The messages; more than SQLite takes in one statement is no problem.

        Returns:
            Message id to its files in order, only for messages that have any.
        """
        _ = turn_ids
        _not_written("af3-file-box")

    def text(self, file_id: str) -> tuple[str, ...]:
        """A file's text, page by page.

        Args:
            file_id: The file.

        Returns:
            Its pages, or an empty tuple for an unknown id.
        """
        _ = file_id
        _not_written("af3-file-box")

    def data(self, file_id: str, thread_id: str) -> tuple[ChatFile, bytes] | None:
        """A sent file with its bytes, for the Owner to open.

        Args:
            file_id: The file.
            thread_id: The chat it must belong to.

        Returns:
            The file and its bytes, or None when this chat has no such file.
        """
        _ = (file_id, thread_id)
        _not_written("af3-file-box")
