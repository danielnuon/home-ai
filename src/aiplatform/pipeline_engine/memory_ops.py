"""The engine's memory and past-chat search endpoints (spec 15.9.3, 15.9.4, 15.9.7; decision 233).

Memory items live in ``memory.db`` and the keyword history index in ``history.db``, both in the
engine's data folder beside ``tasks.db``: the engine is the only writer of memory (15.9.3, the
``memory.*`` tools are lead tools behind the engine's checks), and in Brain's ``local`` mode the
engine runs inside Brain's process as Brain's user. ``memory.db`` carries the ``personal.db``
schema so that ``MemoryStore`` works unchanged; only its ``memories``, ``memory_events`` and one
``principals`` row (the Owner, ``self``) are used.

The one check that is gate enforcement lives here, not in ``MemoryStore``: ``memory.save`` from
chat takes a reference to a message, and the engine saves only when that message is the Owner's
own, in that lead's thread, in a thread that keeps memory (not temporary). The text saved is the
message's text as stored, never text the caller sends (15.9.3, R3).

Every op is Brain's (``ChatEndpoints`` checks the caller's user ID before any of these runs).
"""

import sqlite3
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from aiplatform.history.index import HistoryIndex
from aiplatform.personal.memory import UNDO_MINUTES, MemoryError, MemoryStore, text_hash
from aiplatform.personal.store import migrate, utc_now
from aiplatform.pipeline_engine.endpoints import EndpointError
from aiplatform.pipeline_engine.store import Turn, WorkStore

type Json = dict[str, Any]

OWNER = "owner"
"""The ``principals`` id of the Owner in ``memory.db``."""

KINDS = {"note": "fact", "avoid": "avoid"}
"""Brain's note kinds and the ``memories.kind`` each is stored as."""

DONE_STATES = frozenset({"done", "stopped"})
"""Turn states after which the thread is indexed again for past-chat search."""


class MemoryOpError(EndpointError):
    """A memory request refused; the message is safe to show the Owner."""


def open_memory(path: str, clock: Callable[[], str] = utc_now) -> MemoryStore:
    """Open (and migrate) ``memory.db`` at ``path`` and make sure the Owner's principal exists."""
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    conn.execute(
        "INSERT OR IGNORE INTO principals (id, display_name, relationship) VALUES (?, ?, 'self')",
        (OWNER, "Owner"),
    )
    return MemoryStore(conn, clock=clock)


def open_history(path: str) -> HistoryIndex:
    """Open (and migrate) ``history.db`` at ``path``."""
    return HistoryIndex(sqlite3.connect(path, check_same_thread=False, isolation_level=None))


class MemoryOps:
    """``memory.*`` and ``history.search``, plus the hook that indexes finished turns."""

    def __init__(
        self,
        store: WorkStore,
        memory: MemoryStore,
        history: HistoryIndex,
        paused_flag: Path | None = None,
        clock: Callable[[], str] = utc_now,
    ) -> None:
        """Serve ``memory`` and ``history`` for threads in ``store``.

        Args:
            store: The engine's ``tasks.db``.
            memory: The memory items.
            history: The past-chat index.
            paused_flag: A file whose presence means memory is paused; None keeps the setting
                in this process only (the stand-in).
            clock: ISO UTC time now, for the forget undo window (the store's own clock).
        """
        self.store = store
        self.memory = memory
        self.history = history
        self._flag = paused_flag
        self._clock = clock
        self._paused = paused_flag is not None and paused_flag.exists()
        self._lock = threading.Lock()
        self._forgotten: dict[str, dict[str, Any]] = {}
        self.hidden: Callable[[str], bool] = lambda _thread_id: False
        # Whether a chat is deleted (decision 272); set where the engine is put together.

    def ops(self) -> dict[str, Callable[[Json], Json]]:
        """The operations, by name, for ``ChatEndpoints`` to serve to Brain."""
        return {
            "memory.list": self._list,
            "memory.add": self._add,
            "memory.save": self._save,
            "memory.edit": self._edit,
            "memory.forget": self._forget,
            "memory.restore": self._restore,
            "memory.confirm": self._confirm,
            "memory.dismiss": self._dismiss,
            "memory.pause": self._pause,
            "history.search": self._search,
        }

    # Views

    def _list(self, _: Json) -> Json:
        with self._lock:
            self._expire()
            return {
                "items": self.memory.items(),
                "paused": self._paused,
                "forgotten": [
                    {"id": f["id"], "text": f["text"], "undo_until": self._undo_until(f)}
                    for f in self._forgotten.values()
                ],
                "threads": self._titles(self.memory.items()),
            }

    def _titles(self, items: list[dict[str, Any]]) -> dict[str, Json]:
        """Title and lead of each thread an item was said in, for "Saved from" links."""
        found: dict[str, Json] = {}
        for item in items:
            tid = item.get("source_thread_id")
            if not tid or tid in found or self.hidden(tid):
                continue
            if (thread := self.store.thread(tid)) is not None:
                found[tid] = {"title": thread["title"] or tid, "lead": thread["lead"]}
        return found

    @staticmethod
    def _undo_until(forgotten: dict[str, Any]) -> str:
        at = datetime.fromisoformat(forgotten["forgotten_at"])
        return (at + timedelta(minutes=UNDO_MINUTES)).isoformat()

    def _expire(self) -> None:
        now = datetime.fromisoformat(self._clock())
        for item_id, row in list(self._forgotten.items()):
            if now >= datetime.fromisoformat(self._undo_until(row)):
                del self._forgotten[item_id]

    def for_chat(self, thread: dict[str, Any]) -> list[dict[str, Any]]:
        """Active owner memory items for a chat thread."""
        with self._lock:
            if self._paused or thread.get("temporary"):
                return []
            self._expire()
            return self.memory.items(status="active", scope="owner")

    # Changes

    def _run(self, change: Callable[[], object]) -> Json:
        """Make one change under the lock, turning a refusal into ``MemoryOpError``."""
        with self._lock:
            try:
                change()
            except (MemoryError, sqlite3.IntegrityError) as exc:
                raise MemoryOpError(str(exc)) from None
        return self._list({})

    def _add(self, request: Json) -> Json:
        kind = KINDS.get(str(request.get("kind", "avoid")))
        if kind is None:
            raise MemoryOpError("A note is a note or a topic to avoid.")
        text = str(request.get("text", ""))
        return self._run(
            lambda: self.memory.save(
                text, scope="owner", kind=kind, source="owner_said", principal=OWNER, actor=OWNER
            )
        )

    def _save(self, request: Json) -> Json:
        """Remember one of the Owner's messages: the only way chat writes memory (15.9.3)."""
        turn = self._owner_message(request)
        thread_id = turn.thread_id

        def save() -> None:
            item = self.memory.save(
                turn.text,
                scope="owner",
                kind="fact",
                source="owner_said",
                principal=OWNER,
                actor=f"lead:{request['lead']}",
                thread_id=thread_id,
                message_sha256=text_hash(turn.text),
            )
            saved.append(item)

        saved: list[str] = []
        answer = self._run(save)
        return answer | {"saved": saved[0]}

    def _owner_message(self, request: Json) -> Turn:
        """The referenced turn, if it is the Owner's message in a lead thread that keeps memory."""
        lead = str(request.get("lead", ""))
        thread_id = str(request.get("thread", ""))
        thread = self.store.thread(thread_id)
        if thread is None or thread["lead"] != lead or self.hidden(thread_id):
            raise MemoryOpError("That conversation isn't there.")
        if thread["temporary"]:
            raise MemoryOpError("Not saved: a temporary chat keeps no memory.")
        if thread["data_class"] == "restricted":
            raise MemoryOpError("Not saved: restricted memory arrives with Phase 10.")
        turn = self.store.turn(str(request.get("message", "")))
        if turn is None or turn.thread_id != thread["id"] or turn.author != "owner":
            raise MemoryOpError("Only your own message in this conversation can be remembered.")
        return turn

    def _edit(self, request: Json) -> Json:
        item_id = str(request.get("id", ""))
        text, pinned = request.get("text"), request.get("pinned")

        def edit() -> None:
            if text is not None:
                self.memory.edit(item_id, str(text), actor=OWNER)
            if pinned is not None:
                self.memory.set_pinned(item_id, bool(pinned), actor=OWNER)

        return self._run(edit)

    def _forget(self, request: Json) -> Json:
        item_id = str(request.get("id", ""))

        def forget() -> None:
            self._forgotten[item_id] = self.memory.forget(item_id, actor=OWNER)

        return self._run(forget)

    def _restore(self, request: Json) -> Json:
        item_id = str(request.get("id", ""))

        def restore() -> None:
            row = self._forgotten.pop(item_id, None)
            if row is None:
                raise MemoryError("That note can't be brought back any more.")
            self.memory.restore(row, actor=OWNER)

        return self._run(restore)

    def _confirm(self, request: Json) -> Json:
        item_id = str(request.get("id", ""))
        return self._run(lambda: self.memory.confirm(item_id, actor=OWNER))

    def _dismiss(self, request: Json) -> Json:
        """Turn down a proposed item: it is deleted with no undo."""
        item_id = str(request.get("id", ""))

        def dismiss() -> None:
            row = self.memory.get(item_id)
            if row is None or row["status"] != "proposed":
                raise MemoryError("That note isn't waiting for you.")
            self.memory.forget(item_id, actor=OWNER)

        return self._run(dismiss)

    def _pause(self, request: Json) -> Json:
        with self._lock:
            self._paused = bool(request.get("paused"))
            if self._flag is not None:
                if self._paused:
                    self._flag.touch()
                else:
                    self._flag.unlink(missing_ok=True)
        return self._list({})

    # Past chats

    def _search(self, request: Json) -> Json:
        with self._lock:
            hits = self.history.search(
                str(request.get("words", "")),
                lead=request.get("lead"),
                since=request.get("since"),
                until=request.get("until"),
            )
        return {
            "hits": [
                {
                    "thread": h.thread_id,
                    "title": h.title,
                    "lead": h.lead,
                    "state": h.state,
                    "last_activity": h.last_activity,
                    "excerpts": [{"turn": e.turn_id, "text": e.text} for e in h.excerpts],
                }
                for h in hits
                if not self.hidden(h.thread_id)
            ]
        }

    def index(self, turn: Turn) -> None:
        """Lead-loop listener: index the turn's thread again once a turn has finished."""
        if turn.state not in DONE_STATES:
            return
        self.reindex(turn.thread_id)

    def reindex(self, thread_id: str) -> None:
        """Index a chat's words again, or take them out when it is deleted or gone."""
        with self._lock:
            thread = self.store.thread(thread_id)
            if thread is None or self.hidden(thread_id):
                self.history.remove(thread_id)
                return
            row = dict(thread) | {"summary": thread["outcome"]}
            turns = [
                {"id": t.id, "author": t.author, "text": t.text}
                for t in self.store.turns(thread["id"])
            ]
            # A deletion from here on waits for the lock and then removes what this writes.
            self.history.index_thread(row, turns)

    def unindex(self, thread_id: str) -> None:
        """Take a chat out of the past-chat search; an unknown id changes nothing."""
        with self._lock:
            self.history.remove(thread_id)
