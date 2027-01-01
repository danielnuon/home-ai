"""Messages the Owner saved for after (decision 270).

A message sent while a lead works is answered at once. "Save for after" holds it instead: the
lead goes back to what it was doing, and the message is sent by itself once that reply has ended.
A reply the Owner stops, or one cut off by a restart, sends nothing: what is saved then waits for
"Send now". Kept in ``tasks.db`` beside the threads, so a restart loses nothing.

The docstrings and constants are the contract.
"""

import secrets
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from threading import RLock

MAX_SAVED = 5
"""Messages waiting in one thread at once."""
FULL = "Five messages are already waiting here. Send or remove one first."
GONE = "That message has already been sent or removed."
SCHEMA = """CREATE TABLE IF NOT EXISTS later_messages (
    id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    created TEXT NOT NULL
)"""


class LaterError(ValueError):
    """A message that can't be saved or taken; the message is safe to show."""


@dataclass(frozen=True)
class LaterMessage:
    """One message that waits."""

    id: str
    thread_id: str
    text: str
    created: str


class LaterBox:
    """The saved messages of every thread, oldest first; safe to share between threads."""

    def __init__(
        self, conn: sqlite3.Connection, lock: RLock, clock: Callable[[], datetime]
    ) -> None:
        """Use the task store's connection, lock and clock, and create the table."""
        self.conn = conn
        self.lock = lock
        self.clock = clock
        with lock:
            conn.execute(SCHEMA)

    def add(self, thread_id: str, text: str) -> LaterMessage:
        """Save a message at the end of its thread's line.

        Args:
            thread_id: The thread it will be sent in.
            text: The Owner's words, unchanged.

        Returns:
            The saved message, with id ``"L-"`` and 8 random uppercase hex digits.

        Raises:
            LaterError: :data:`FULL`, when :data:`MAX_SAVED` already wait there.
        """
        with self.lock:
            count = self.conn.execute(
                "SELECT COUNT(*) FROM later_messages WHERE thread_id = ?",
                (thread_id,),
            ).fetchone()[0]
            if count >= MAX_SAVED:
                raise LaterError(FULL)
            msg_id = "L-" + secrets.token_hex(4).upper()
            now = self.clock().isoformat()
            self.conn.execute(
                "INSERT INTO later_messages (id, thread_id, text, created) VALUES (?,?,?,?)",
                (msg_id, thread_id, text, now),
            )
            return LaterMessage(msg_id, thread_id, text, now)

    def waiting(self, thread_id: str) -> list[LaterMessage]:
        """The thread's saved messages, oldest first, by when they were added.

        Args:
            thread_id: The thread.

        Returns:
            The messages; empty when none wait.
        """
        with self.lock:
            rows = self.conn.execute(
                "SELECT id, thread_id, text, created FROM later_messages "
                "WHERE thread_id = ? ORDER BY rowid",
                (thread_id,),
            ).fetchall()
            return [LaterMessage(r["id"], r["thread_id"], r["text"], r["created"]) for r in rows]

    def take(self, thread_id: str, later_id: str | None = None) -> LaterMessage | None:
        """Remove a message and return it, in one step, so it can be sent only once.

        Args:
            thread_id: The thread.
            later_id: Which one; None for the oldest.

        Returns:
            The message, or None when no message is waiting and ``later_id`` is None.

        Raises:
            LaterError: :data:`GONE`, when ``later_id`` is given and isn't waiting in that thread.
        """
        with self.lock:
            if later_id is None:
                row = self.conn.execute(
                    "SELECT rowid, id, thread_id, text, created FROM later_messages "
                    "WHERE thread_id = ? ORDER BY rowid LIMIT 1",
                    (thread_id,),
                ).fetchone()
                if row is None:
                    return None
                self.conn.execute(
                    "DELETE FROM later_messages WHERE rowid = ?",
                    (row["rowid"],),
                )
                return LaterMessage(row["id"], row["thread_id"], row["text"], row["created"])
            row = self.conn.execute(
                "SELECT rowid, id, thread_id, text, created FROM later_messages "
                "WHERE id = ? AND thread_id = ?",
                (later_id, thread_id),
            ).fetchone()
            if row is None:
                raise LaterError(GONE)
            self.conn.execute(
                "DELETE FROM later_messages WHERE rowid = ?",
                (row["rowid"],),
            )
            return LaterMessage(row["id"], row["thread_id"], row["text"], row["created"])
