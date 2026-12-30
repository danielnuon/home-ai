"""Pinned, archived and deleted chats, and what is deleted for good (decision 272).

Archiving only hides a chat. Deleting takes it off the list and out of every lead's reach and every
search at once, and keeps it :data:`KEEP_DAYS` days so the Owner can put it back; then it is gone
for good, without asking again. A temporary chat is gone for good :data:`TEMPORARY_HOURS` hours
after it was started, unless the Owner kept it (15.9.6).

`ChatShelf.purge` is the only code that deletes a chat's words, and it can't be undone. It runs for
a chat the Owner deleted and then deleted for good, and from `ChatShelf.sweep` for one that is
`ChatShelf.due`. Nothing a model writes can reach any of this: no tool calls it.

``unindex`` waits on the search's own lock, and the search reads the store while it holds that lock,
so nothing here calls ``unindex`` while holding ``store.lock``: that would be a deadlock.

Queue tasks cl1 and cl2 write the bodies; the docstrings and constants are the contract.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, NoReturn

from aiplatform.pipeline_engine.store import WorkStore

KEEP_DAYS = 30
"""How long a deleted chat can be put back."""
TEMPORARY_HOURS = 24
"""How long after it was started a temporary chat is kept. Brain shows the same time."""
TITLE_CHARS = 80
"""The longest name a chat can have."""

NO_TITLE = "Write a name first."
NOT_A_CHAT = "This chat belongs to other work, so it can only be archived."
NOT_DELETED = "Delete the chat first."
WRITING = "A reply is being written. Stop it first."

SCHEMA = """CREATE TABLE IF NOT EXISTS chat_shelf (
    thread_id TEXT PRIMARY KEY REFERENCES threads(id) ON DELETE CASCADE,
    pinned INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1)),
    archived_at TEXT,
    deleted_at TEXT
)"""


class ShelfError(ValueError):
    """A change to a chat that is refused; the message is safe to show."""


@dataclass(frozen=True)
class Shelved:
    """Where one chat stands. A chat without a row in the table has the defaults."""

    pinned: bool = False
    archived_at: str | None = None
    deleted_at: str | None = None


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


class ChatShelf:
    """Where every chat stands; safe to share between threads."""

    def __init__(
        self,
        store: WorkStore,
        busy: Callable[[str], bool],
        unindex: Callable[[str], None],
    ) -> None:
        """Use the store's connection, lock and clock, and create the table.

        Args:
            store: The engine's ``tasks.db``.
            busy: Whether a reply is being written in a thread (``LeadLoop.busy``).
            unindex: Takes a thread out of the past-chat search; an unknown id changes nothing.
        """
        self.store = store
        self.busy = busy
        self.unindex = unindex
        with store.lock:
            store.conn.execute("PRAGMA secure_delete = ON")
            store.conn.execute(SCHEMA)

    def state(self, thread_id: str) -> Shelved:
        """Where a chat stands.

        Args:
            thread_id: The thread.

        Returns:
            Its row, or the defaults when it has none.
        """
        with self.store.lock:
            row = self.store._one(
                "SELECT pinned, archived_at, deleted_at FROM chat_shelf WHERE thread_id = ?",
                thread_id,
            )
        if row is None:
            return Shelved()
        return Shelved(
            pinned=bool(row["pinned"]),
            archived_at=row["archived_at"],
            deleted_at=row["deleted_at"],
        )

    def pin(self, thread_id: str, pinned: bool) -> None:
        """Keep a chat at the top of the list, or stop.

        Args:
            thread_id: The thread.
            pinned: Whether it is pinned from now on.
        """
        with self.store.lock:
            self.store.conn.execute(
                "INSERT INTO chat_shelf (thread_id, pinned) VALUES (?, ?)"
                " ON CONFLICT(thread_id) DO UPDATE SET pinned = excluded.pinned",
                (thread_id, int(pinned)),
            )

    def archive(self, thread_id: str) -> None:
        """Hide a chat until it is put back. A chat that is archived already keeps its time.

        Args:
            thread_id: The thread.
        """
        now = self.store.now()
        with self.store.lock:
            self.store.conn.execute(
                "INSERT INTO chat_shelf (thread_id, archived_at) VALUES (?, ?)"
                " ON CONFLICT(thread_id) DO UPDATE SET"
                " archived_at = COALESCE(chat_shelf.archived_at, excluded.archived_at)",
                (thread_id, now),
            )

    def delete(self, thread_id: str) -> None:
        """Mark a chat deleted now and take it out of the search. Its words stay.

        A chat that is deleted already keeps its time, so its 30 days don't start again.

        Args:
            thread_id: The thread.

        Raises:
            ShelfError: :data:`NOT_A_CHAT`, when the thread's kind isn't ``conversation``.
            KeyError: No such thread.
        """
        thread = self.store.thread(thread_id)
        if thread is None:
            raise KeyError(thread_id)
        if thread["kind"] != "conversation":
            raise ShelfError(NOT_A_CHAT)
        now = self.store.now()
        with self.store.lock:
            self.store.conn.execute(
                "INSERT INTO chat_shelf (thread_id, deleted_at) VALUES (?, ?)"
                " ON CONFLICT(thread_id) DO UPDATE SET"
                " deleted_at = COALESCE(chat_shelf.deleted_at, excluded.deleted_at)",
                (thread_id, now),
            )
        self.unindex(thread_id)

    def put_back(self, thread_id: str) -> None:
        """Return a chat to the list: neither archived nor deleted. A pin stays as it was.

        Args:
            thread_id: The thread.
        """
        with self.store.lock:
            self.store.conn.execute(
                "INSERT INTO chat_shelf (thread_id, archived_at, deleted_at)"
                " VALUES (?, NULL, NULL)"
                " ON CONFLICT(thread_id) DO UPDATE SET"
                " archived_at = NULL, deleted_at = NULL",
                (thread_id,),
            )

    def away(self) -> dict[str, Shelved]:
        """Every chat that is archived or deleted, by thread id.

        Returns:
            The chats; one that is both counts as deleted for whoever reads it.
        """
        with self.store.lock:
            rows = self.store._rows(
                "SELECT thread_id, pinned, archived_at, deleted_at"
                " FROM chat_shelf WHERE archived_at IS NOT NULL OR deleted_at IS NOT NULL"
            )
        return {
            row["thread_id"]: Shelved(
                pinned=bool(row["pinned"]),
                archived_at=row["archived_at"],
                deleted_at=row["deleted_at"],
            )
            for row in rows
        }

    def gone_at(self, thread: dict[str, Any]) -> datetime | None:
        """When a chat is gone for good.

        Args:
            thread: The thread's row.

        Returns:
            :data:`KEEP_DAYS` days after it was deleted, or :data:`TEMPORARY_HOURS` hours after it
            was created if it is temporary; the earlier of the two when both apply, None when
            neither does.
        """
        _ = thread
        _not_written("cl2-purge")

    def due(self, thread: dict[str, Any]) -> bool:
        """Whether a chat's time is up. The one place that decides what goes without asking.

        Args:
            thread: The thread's row.

        Returns:
            True when `gone_at` is a time that is now or past.
        """
        _ = thread
        _not_written("cl2-purge")

    def purge(self, thread_id: str) -> None:
        """Delete a chat for good: its messages, sessions, summaries and saved messages.

        It leaves the search first, then one transaction takes everything else, so a chat is either
        whole or gone and none of its words outlive it. Everything is checked again inside that
        transaction, as a reply may have started meanwhile. Notes the Owner saved from it stay in
        memory, and chats branched from it stay, no longer linked to it.

        Args:
            thread_id: The thread.

        Raises:
            ShelfError: :data:`NOT_DELETED`, when the chat is neither deleted nor `due`;
                :data:`NOT_A_CHAT`, when its kind isn't ``conversation``; :data:`WRITING`, while
                a reply is being written in it. Nothing is deleted then.
            KeyError: No such thread.
        """  # noqa: DOC502 raised by the body the queue task writes
        _ = thread_id
        _not_written("cl2-purge")

    def sweep(self) -> list[str]:
        """Purge every chat that is `due`, skipping one that can't be purged now.

        Returns:
            The ids of the chats that are gone.
        """
        _not_written("cl2-purge")
