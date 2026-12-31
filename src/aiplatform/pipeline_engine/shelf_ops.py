"""What the Owner can do with a chat in Brain's list (decision 272).

Every op is Brain's (``ChatEndpoints`` checks the caller first), and no tool offers any of them
to a model.
"""

from collections.abc import Callable
from typing import Any

from aiplatform.audit_logger.client import AuditSink
from aiplatform.pipeline_engine.chat_shelf import (
    NO_TITLE,
    NOT_DELETED,
    TITLE_CHARS,
    ChatShelf,
    ShelfError,
)
from aiplatform.pipeline_engine.endpoints import EndpointError

type Json = dict[str, Any]

NOT_FOUND = "That chat isn't in this list."


def _plain(op: Callable[[Json], Json]) -> Callable[[Json], Json]:
    """Wrap an op to turn ShelfError into EndpointError."""

    def wrapper(request: Json) -> Json:
        try:
            return op(request)
        except ShelfError as error:
            raise EndpointError(str(error)) from None

    return wrapper


class ShelfOps:
    """Chat list operations for the Owner."""

    def __init__(
        self,
        shelf: ChatShelf,
        halt: Callable[[str], bool],
        reindex: Callable[[str], None],
        audit: AuditSink,
    ) -> None:
        """Serve chat list operations.

        Args:
            shelf: The chat shelf to operate on.
            halt: Stops a reply being written in a thread.
            reindex: Re-indexes a thread in the search.
            audit: Records audit events.
        """
        self.shelf = shelf
        self.halt = halt
        self.reindex = reindex
        self.audit = audit

    def _check(self, request: Json) -> str:
        """Check the thread exists and belongs to the request lead.

        Args:
            request: The incoming request dict.

        Returns:
            The thread id.

        Raises:
            EndpointError: If the thread is missing or has another lead.
        """
        thread_id: str | None = request.get("thread")
        if thread_id is None:
            raise EndpointError(NOT_FOUND)
        thread = self.shelf.store.thread(thread_id)
        if thread is None or thread["lead"] != request.get("lead"):
            raise EndpointError(NOT_FOUND)
        return thread_id

    def _check_not_deleted(self, thread_id: str) -> None:
        """Refuse if the chat has been deleted.

        Args:
            thread_id: The thread to check.

        Raises:
            EndpointError: If the chat is deleted.
        """
        if self.shelf.state(thread_id).deleted_at is not None:
            raise EndpointError(NOT_FOUND)

    def rename(self, request: Json) -> Json:
        """Rename a chat.

        Args:
            request: The request with ``thread``, ``lead``, and ``title``.

        Returns:
            {``thread_id``: the thread id}.

        Raises:
            EndpointError: If the thread is missing, has another lead, or title is empty.
        """
        thread_id = self._check(request)
        self._check_not_deleted(thread_id)
        title = " ".join(str(request.get("title", "")).split())
        if not title:
            raise EndpointError(NO_TITLE)
        title = title[:TITLE_CHARS].strip()
        self.shelf.store.set_thread(thread_id, title=title)
        self.reindex(thread_id)
        self.audit.emit({"event": "owner_command", "command": "chat.rename", "thread": thread_id})
        return {"thread_id": thread_id}

    def pin(self, request: Json) -> Json:
        """Pin or unpin a chat.

        Args:
            request: The request with ``thread``, ``lead``, and ``pinned``.

        Returns:
            {``thread_id``: the thread id}.

        Raises:
            EndpointError: If the thread is missing, has another lead, or pinned is not bool.
        """
        thread_id = self._check(request)
        self._check_not_deleted(thread_id)
        pinned = request.get("pinned")
        if not isinstance(pinned, bool):
            raise EndpointError("Say whether to pin it.")
        self.shelf.pin(thread_id, pinned)
        self.audit.emit({"event": "owner_command", "command": "chat.pin", "thread": thread_id})
        return {"thread_id": thread_id}

    def archive(self, request: Json) -> Json:
        """Archive a chat.

        Args:
            request: The request with ``thread`` and ``lead``.

        Returns:
            {``thread_id``: the thread id}.
        """
        thread_id = self._check(request)
        self._check_not_deleted(thread_id)
        self.shelf.archive(thread_id)
        self.audit.emit({"event": "owner_command", "command": "chat.archive", "thread": thread_id})
        return {"thread_id": thread_id}

    def put_back(self, request: Json) -> Json:
        """Put back an archived chat.

        Args:
            request: The request with ``thread`` and ``lead``.

        Returns:
            {``thread_id``: the thread id}.
        """
        thread_id = self._check(request)
        self.shelf.put_back(thread_id)
        self.reindex(thread_id)
        self.audit.emit({"event": "owner_command", "command": "chat.put_back", "thread": thread_id})
        return {"thread_id": thread_id}

    def delete(self, request: Json) -> Json:
        """Delete a chat.

        Args:
            request: The request with ``thread`` and ``lead``.

        Returns:
            {``thread_id``: the thread id}.
        """
        thread_id = self._check(request)
        self._check_not_deleted(thread_id)
        self.shelf.delete(thread_id)
        self.halt(thread_id)
        self.audit.emit({"event": "owner_command", "command": "chat.delete", "thread": thread_id})
        return {"thread_id": thread_id}

    def purge(self, request: Json) -> Json:
        """Purge a chat that is past its deletion time.

        Args:
            request: The request with ``thread`` and ``lead``.

        Returns:
            {``thread_id``: the thread id}.

        Raises:
            EndpointError: If the thread is missing, has another lead, or isn't deleted.
        """
        thread_id = self._check(request)
        state = self.shelf.state(thread_id)
        if state.deleted_at is None:
            raise EndpointError(NOT_DELETED)
        self.shelf.purge(thread_id)
        self.audit.emit({"event": "owner_command", "command": "chat.purge", "thread": thread_id})
        return {"thread_id": thread_id}

    def sweep(self, request: Json) -> Json:
        """Sweep deleted chats past their time.

        Args:
            request: The request with ``thread`` and ``lead``.

        Returns:
            {``gone``: list of thread ids that were purged}.
        """
        gone = self.shelf.sweep()
        for tid in gone:
            self.audit.emit({"event": "chat.gone", "thread": tid})
        return {"gone": gone}

    def ops(self) -> dict[str, Callable[[Json], Json]]:
        """The operations, by name, for ``ChatEndpoints`` to serve to Brain.

        Returns:
            A dict mapping operation names to wrapped callables.
        """
        return {
            "chat.rename": _plain(self.rename),
            "chat.pin": _plain(self.pin),
            "chat.archive": _plain(self.archive),
            "chat.put_back": _plain(self.put_back),
            "chat.delete": _plain(self.delete),
            "chat.purge": _plain(self.purge),
            "chat.sweep": _plain(self.sweep),
        }
