"""The files of the engine's chats, kept in ``tasks.db`` (spec v2 section 21.1).

A file belongs to one chat and goes with it: when the chat is deleted for good, its files leave in
the same transaction. One that was picked and never sent belongs to no chat, and goes a day later.
The bytes are kept only so the Owner can open the file again; everything else uses the text.

The docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

import secrets
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta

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

    @contextmanager
    def _unit(self) -> Iterator[None]:
        """Hold the lock; keep all that is written inside, or none of it on an error."""
        conn = self.store.conn
        with self.store.lock:
            outermost = not conn.in_transaction
            conn.execute("SAVEPOINT files")
            try:
                yield
                # For the outermost savepoint this is the commit, which another reader can refuse.
                conn.execute("RELEASE files")
            except BaseException:
                if not outermost:
                    conn.execute("ROLLBACK TO files")
                    conn.execute("RELEASE files")
                elif conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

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
        """
        now = self.store.clock()
        cutoff = (now - timedelta(hours=UNSENT_HOURS)).isoformat()
        with self.store.lock:
            # Outside the unit: a refused file must not bring the old ones back.
            self.store.conn.execute(
                "DELETE FROM chat_files WHERE thread_id IS NULL AND added <= ?", (cutoff,)
            )
        with self._unit():
            count = self.store.conn.execute(
                "SELECT COUNT(*) FROM chat_files WHERE thread_id IS NULL"
            ).fetchone()[0]
            if count >= MAX_UNSENT:
                raise FileBoxError(UNSENT_FULL)
            file_id = "F-" + secrets.token_hex(8)
            self.store.conn.execute(
                "INSERT INTO chat_files "
                "(id, thread_id, name, kind, pages, cut, size, added, data) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    file_id,
                    None,
                    file.name,
                    file.kind,
                    len(file.pages),
                    int(file.cut),
                    len(data),
                    now.isoformat(),
                    data,
                ),
            )
            for page_num, page_text in enumerate(file.pages, 1):
                self.store.conn.execute(
                    "INSERT INTO chat_file_pages (file_id, page, text) VALUES (?,?,?)",
                    (file_id, page_num, page_text),
                )
            return ChatFile(
                id=file_id,
                name=file.name,
                kind=file.kind,
                pages=len(file.pages),
                cut=bool(file.cut),
                size=len(data),
            )

    def drop(self, file_id: str) -> None:
        """Delete a file that wasn't sent. One that was sent, or an unknown id, stays as it is.

        Args:
            file_id: The file.
        """
        with self.store.lock:
            self.store.conn.execute(
                "DELETE FROM chat_files WHERE id = ? AND thread_id IS NULL", (file_id,)
            )

    def check(self, file_ids: Sequence[str]) -> None:
        """Refuse files that can't be sent with one message.

        Args:
            file_ids: The files the Owner sends.

        Raises:
            FileBoxError: :data:`TOO_MANY` for more than :data:`MAX_FILES`; :data:`GONE` when one is
                unknown, sent already or named twice.
        """
        if len(file_ids) > MAX_FILES:
            raise FileBoxError(TOO_MANY)
        with self.store.lock:
            placeholders = ",".join("?" for _ in file_ids)
            rows = self.store.conn.execute(
                "SELECT id FROM chat_files WHERE id IN ("
                + placeholders
                + ") AND thread_id IS NULL",
                tuple(file_ids),
            ).fetchall()
            existing = {row["id"] for row in rows}
            for fid in file_ids:
                if fid not in existing:
                    raise FileBoxError(GONE)
            if len(existing) != len(file_ids):
                raise FileBoxError(GONE)

    def attach(self, file_ids: Sequence[str], thread_id: str, turn_id: str) -> None:
        """Give unsent files to a chat and to one of its messages, in this order.

        `check` first, then all of them or, on any error, none.

        Args:
            file_ids: The files.
            thread_id: The chat.
            turn_id: The Owner's message.
        """
        with self._unit():
            self.check(file_ids)
            for i, fid in enumerate(file_ids):
                self.store.conn.execute(
                    "UPDATE chat_files SET thread_id = ? WHERE id = ? AND thread_id IS NULL",
                    (thread_id, fid),
                )
                self.store.conn.execute(
                    "INSERT INTO chat_file_turns (turn_id, place, file_id) VALUES (?,?,?)",
                    (turn_id, i, fid),
                )

    def carry(self, from_turn: str, to_turn: str) -> None:
        """Give an edited message the files of the one it replaces. Both then have them.

        Args:
            from_turn: The message that was edited.
            to_turn: The new one, in the same chat.
        """
        with self.store.lock:
            self.store.conn.execute(
                "INSERT INTO chat_file_turns "
                "(turn_id, place, file_id) "
                "SELECT ?, place, file_id "
                "FROM chat_file_turns "
                "WHERE turn_id = ?",
                (to_turn, from_turn),
            )

    def of_turns(self, turn_ids: Sequence[str]) -> dict[str, list[ChatFile]]:
        """The files of some messages.

        Args:
            turn_ids: The messages; more than SQLite takes in one statement is no problem.

        Returns:
            Message id to its files in order, only for messages that have any.
        """
        result: dict[str, list[ChatFile]] = {}
        with self.store.lock:
            for i in range(0, len(turn_ids), 500):
                batch = turn_ids[i : i + 500]
                placeholders = ",".join("?" for _ in batch)
                sql = (
                    "SELECT cft.turn_id, cf.id, cf.name, cf.kind, cf.pages, "
                    "cf.cut, cf.size "
                    "FROM chat_file_turns cft "
                    "JOIN chat_files cf ON cf.id = cft.file_id "
                    "WHERE cft.turn_id IN (" + placeholders + ") "
                    "ORDER BY cft.turn_id, cft.place"
                )
                rows = self.store.conn.execute(sql, batch).fetchall()
                for row in rows:
                    self._add_file_to_turn(result, row)
            return result

    def _add_file_to_turn(
        self,
        result: dict[str, list[ChatFile]],
        row: sqlite3.Row,
    ) -> None:
        """Add a file row to a turn's result list."""
        tid = row["turn_id"]
        if tid not in result:
            result[tid] = []
        result[tid].append(
            ChatFile(
                id=row["id"],
                name=row["name"],
                kind=row["kind"],
                pages=row["pages"],
                cut=bool(row["cut"]),
                size=row["size"],
            )
        )

    def text(self, file_id: str) -> tuple[str, ...]:
        """A file's text, page by page.

        Args:
            file_id: The file.

        Returns:
            Its pages, or an empty tuple for an unknown id.
        """
        with self.store.lock:
            rows = self.store.conn.execute(
                "SELECT text FROM chat_file_pages WHERE file_id = ? ORDER BY page", (file_id,)
            ).fetchall()
            return tuple(row["text"] for row in rows)

    def data(self, file_id: str, thread_id: str) -> tuple[ChatFile, bytes] | None:
        """A sent file with its bytes, for the Owner to open.

        Args:
            file_id: The file.
            thread_id: The chat it must belong to.

        Returns:
            The file and its bytes, or None when this chat has no such file.
        """
        with self.store.lock:
            row = self.store.conn.execute(
                "SELECT id, name, kind, pages, cut, size, data "
                "FROM chat_files "
                "WHERE id = ? AND thread_id = ?",
                (file_id, thread_id),
            ).fetchone()
            if row is None:
                return None
            return (
                ChatFile(
                    id=row["id"],
                    name=row["name"],
                    kind=row["kind"],
                    pages=row["pages"],
                    cut=bool(row["cut"]),
                    size=row["size"],
                ),
                row["data"],
            )
