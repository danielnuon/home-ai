"""Chat list: archived and deleted chats leave the list (spec cl5-shelf-list)."""

import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from aiplatform.pipeline_engine.chat_shelf import KEEP_DAYS, ChatShelf
from aiplatform.pipeline_engine.endpoints import Callers
from aiplatform.pipeline_engine.front_door import load_front_door
from aiplatform.pipeline_engine.standin import POLICY_TEMPLATE, StandInEngine, StandInOptions
from aiplatform.pipeline_engine.standin import build_standin as build
from aiplatform.policy import load_policy

UID = os.getuid()
ADAPTER = UID + 1
OWNER = "123456789012345678"
ASSISTANT = "1001"
CHANNELS = Path(__file__).resolve().parents[2] / "config" / "channels.yaml"


class Clock:
    """A clock the tests move by hand."""

    def __init__(self) -> None:
        """Start at a fixed time."""
        self.now = datetime(2026, 12, 3, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        """The current time."""
        return self.now


def front_door() -> Any:
    """The front door with the Owner's ID and ``#assistant`` given a channel ID."""
    door = load_front_door(OWNER, CHANNELS, load_policy(POLICY_TEMPLATE).raw)
    return door.__class__(door.owner_id, {ASSISTANT: "atlas"}, door.accept)


def make_engine(**options: Any) -> StandInEngine:
    """The stand-in engine with Brain's and the adapter's user IDs, and the front door."""
    callers = Callers(brain=frozenset({UID}), adapter=frozenset({ADAPTER}))
    return build(StandInOptions(callers=callers, front_door=front_door(), **options))


def chat(e: StandInEngine, text: str, thread: str | None = None, lead: str = "atlas") -> str:
    """Send a web message, wait for the reply, and return the thread id."""
    request: dict[str, Any] = {"op": "chat.send", "lead": lead, "text": text}
    if thread:
        request["thread"] = thread
    answer = e.endpoints.handle(UID, request)
    assert answer["ok"], answer
    wait_idle(e, answer["thread_id"])
    return str(answer["thread_id"])


def wait_idle(e: StandInEngine, thread_id: str) -> None:
    """Wait until no reply is being written in the thread."""
    deadline = time.monotonic() + 5
    while e.loop.busy(thread_id) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not e.loop.busy(thread_id)


def make_thread(e: StandInEngine, text: str, lead: str = "atlas", temporary: bool = False) -> str:
    """Create a thread with the given lead and return its id."""
    request: dict[str, Any] = {"op": "chat.send", "lead": lead, "text": text}
    if temporary:
        request["temporary"] = True
    answer = e.endpoints.handle(UID, request)
    assert answer["ok"], answer
    wait_idle(e, answer["thread_id"])
    return str(answer["thread_id"])


class TestShelfWithoutShelf:
    """Without a shelf: no put_away key, pinned False."""

    def test_no_put_away_key(self) -> None:
        """No shelf means no put_away in threads response."""
        e = make_engine()
        e.endpoints.shelf = None
        _ = chat(e, "hello")
        answer = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        assert "put_away" not in answer
        assert "threads" in answer

    def test_pinned_false(self) -> None:
        """Without a shelf, pinned is False in thread_view."""
        e = make_engine()
        e.endpoints.shelf = None
        t = chat(e, "hello")
        answer = e.endpoints.handle(UID, {"op": "chat.thread", "lead": "atlas", "thread": t})
        assert answer["thread"]["pinned"] is False


class TestShelfArchivedDeleted:
    """Archived, deleted, and both: each chat is in exactly the right list."""

    def test_archived_in_put_away(self) -> None:
        """An archived chat appears in put_away.archived."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t1 = make_thread(e, "archived chat")
        e.endpoints.shelf.archive(t1)
        _ = t1  # used below
        answer = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        assert "put_away" in answer
        archived_ids = [c["id"] for c in answer["put_away"]["archived"]]
        assert t1 in archived_ids
        threads_ids = [c["id"] for c in answer["threads"]]
        assert t1 not in threads_ids

    def test_deleted_in_put_away(self) -> None:
        """A deleted chat appears in put_away.deleted with gone_at."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t2 = make_thread(e, "deleted chat")
        e.endpoints.shelf.delete(t2)
        answer = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        deleted = answer["put_away"]["deleted"]
        deleted_ids = [c["id"] for c in deleted]
        assert t2 in deleted_ids
        gone_entry = next(c for c in deleted if c["id"] == t2)
        assert "gone_at" in gone_entry
        # gone_at should be 30 days after delete
        gone_at = datetime.fromisoformat(gone_entry["gone_at"])
        expected = e.store.clock() + timedelta(days=KEEP_DAYS)
        assert abs((gone_at - expected).total_seconds()) < 2

    def test_both_only_in_deleted(self) -> None:
        """A chat that is both archived and deleted is only in deleted."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t3 = make_thread(e, "both chat")
        e.endpoints.shelf.archive(t3)
        e.endpoints.shelf.delete(t3)
        answer = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        archived_ids = [c["id"] for c in answer["put_away"]["archived"]]
        deleted_ids = [c["id"] for c in answer["put_away"]["deleted"]]
        assert t3 not in archived_ids
        assert t3 in deleted_ids

    def test_other_lead_not_in_lists(self) -> None:
        """Another lead's chats are in none of the lists."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        other = make_thread(e, "other chat", lead="spark")
        e.endpoints.shelf.archive(other)
        answer = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        all_ids = []
        for c in answer["threads"]:
            all_ids.append(c["id"])
        for c in answer["put_away"]["archived"]:
            all_ids.append(c["id"])
        for c in answer["put_away"]["deleted"]:
            all_ids.append(c["id"])
        assert other not in all_ids

    def test_gone_at_temporary(self) -> None:
        """A temporary chat deleted at once has gone_at = 24h after creation."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t_temp = make_thread(e, "temp", temporary=True)
        e.endpoints.shelf.delete(t_temp)
        threads_answer = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        deleted = threads_answer["put_away"]["deleted"]
        gone_entry = next(c for c in deleted if c["id"] == t_temp)
        gone_at = datetime.fromisoformat(gone_entry["gone_at"])
        # 24 hours after creation
        expected = e.store.clock() + timedelta(hours=24)
        assert abs((gone_at - expected).total_seconds()) < 2


class TestShelfDueNotInList:
    """A chat that is due is in no list."""

    def test_due_not_in_any_list(self) -> None:
        """A due chat is not in threads, archived, or deleted."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t = make_thread(e, "due chat")
        e.endpoints.shelf.delete(t)
        # Advance clock past the due time
        clock.now = clock.now + timedelta(days=31)
        answer = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        all_ids = []
        for c in answer["threads"]:
            all_ids.append(c["id"])
        for c in answer["put_away"]["archived"]:
            all_ids.append(c["id"])
        for c in answer["put_away"]["deleted"]:
            all_ids.append(c["id"])
        assert t not in all_ids


class TestShelfRefusedCommands:
    """Commands are refused for a deleted chat and change nothing."""

    def _setup_deleted(self) -> tuple[StandInEngine, str]:
        """Create engine with a deleted chat."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t = make_thread(e, "to delete")
        e.endpoints.shelf.delete(t)
        return e, t

    def _thread_refused(self, e: StandInEngine, t: str) -> None:
        """chat.thread is refused for deleted chat."""
        answer = e.endpoints.handle(UID, {"op": "chat.thread", "lead": "atlas", "thread": t})
        assert not answer["ok"]

    def _send_refused(self, e: StandInEngine, t: str) -> None:
        """chat.send to deleted chat is refused."""
        answer = e.endpoints.handle(UID, {"op": "chat.send", "thread": t, "text": "hi"})
        assert not answer["ok"]

    def _edit_refused(self, e: StandInEngine, t: str) -> None:
        """chat.edit is refused for deleted chat."""
        turns_list = e.store.turns(t)
        if turns_list:
            turn_id = turns_list[0].id
            answer = e.endpoints.handle(
                UID, {"op": "chat.edit", "thread": t, "turn": turn_id, "text": "new"}
            )
            assert not answer["ok"]

    def _regenerate_refused(self, e: StandInEngine, t: str) -> None:
        """chat.regenerate is refused for deleted chat."""
        turns_list = e.store.turns(t)
        if turns_list:
            turn_id = turns_list[0].id
            answer = e.endpoints.handle(
                UID, {"op": "chat.regenerate", "thread": t, "turn": turn_id}
            )
            assert not answer["ok"]

    def _branch_refused(self, e: StandInEngine, t: str) -> None:
        """chat.branch is refused for deleted chat."""
        answer = e.endpoints.handle(UID, {"op": "chat.branch", "thread": t, "lead": "atlas"})
        assert not answer["ok"]

    def _stop_refused(self, e: StandInEngine, t: str) -> None:
        """chat.stop is refused for deleted chat."""
        answer = e.endpoints.handle(UID, {"op": "chat.stop", "thread": t, "lead": "atlas"})
        assert not answer["ok"]

    def _resolve_refused(self, e: StandInEngine, t: str) -> None:
        """work.resolve is refused for deleted chat."""
        answer = e.endpoints.handle(UID, {"op": "work.resolve", "thread": t})
        assert not answer["ok"]

    def _move_refused(self, e: StandInEngine, t: str) -> None:
        """work.move is refused for deleted chat."""
        answer = e.endpoints.handle(UID, {"op": "work.move", "thread": t, "lead": "spark"})
        assert not answer["ok"]

    def test_all_refused(self) -> None:
        """All commands are refused for a deleted chat."""
        e, t = self._setup_deleted()
        self._thread_refused(e, t)
        self._send_refused(e, t)
        self._edit_refused(e, t)
        self._regenerate_refused(e, t)
        self._branch_refused(e, t)
        self._stop_refused(e, t)
        self._resolve_refused(e, t)
        self._move_refused(e, t)

    def test_no_changes(self) -> None:
        """Refused commands change nothing."""
        e, t = self._setup_deleted()
        before = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        before_threads = len(before["threads"])
        self._send_refused(e, t)
        after = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        after_threads = len(after["threads"])
        assert before_threads == after_threads


class TestShelfThreadOpensArchived:
    """chat.thread opens an archived one."""

    def test_archived_thread_opens(self) -> None:
        """chat.thread succeeds for an archived chat."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t = make_thread(e, "archived for thread")
        e.endpoints.shelf.archive(t)
        answer = e.endpoints.handle(UID, {"op": "chat.thread", "lead": "atlas", "thread": t})
        assert answer["ok"]
        assert "thread" in answer


class TestShelfPutBack:
    """A message to an archived chat puts it back and is answered."""

    def test_archived_chat_put_back(self) -> None:
        """Sending to archived chat puts it back on the list."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t = make_thread(e, "archived and sent")
        e.endpoints.shelf.archive(t)
        # Verify it's in archived
        before = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        archived_ids = [c["id"] for c in before["put_away"]["archived"]]
        assert t in archived_ids
        # Send to it
        answer = e.endpoints.handle(
            UID, {"op": "chat.send", "thread": t, "text": "put me back", "lead": "atlas"}
        )
        assert answer["ok"]
        wait_idle(e, answer["thread_id"])
        # Verify it's back on the list
        after = e.endpoints.handle(UID, {"op": "chat.threads", "lead": "atlas"})
        thread_ids = [c["id"] for c in after["threads"]]
        assert t in thread_ids
        assert t not in [c["id"] for c in after["put_away"]["archived"]]

    def test_pin_stays(self) -> None:
        """After put_back, the pin is still there."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t = make_thread(e, "pinned archived")
        e.endpoints.shelf.pin(t, True)
        e.endpoints.shelf.archive(t)
        # Send to put back
        answer = e.endpoints.handle(
            UID, {"op": "chat.send", "thread": t, "text": "back", "lead": "atlas"}
        )
        assert answer["ok"]
        wait_idle(e, answer["thread_id"])
        # Check pinned is still True
        thread_answer = e.endpoints.handle(UID, {"op": "chat.thread", "lead": "atlas", "thread": t})
        assert thread_answer["thread"]["pinned"] is True


class TestShelfBoardNoAway:
    """work.board has neither archived nor deleted."""

    def test_board_excludes_away(self) -> None:
        """work.board excludes archived and deleted chats."""
        e = make_engine()
        clock = Clock()
        e.store.clock = clock
        e.endpoints.shelf = ChatShelf(e.store, e.loop.busy, lambda _: None)
        t_normal = make_thread(e, "normal")
        t_archived = make_thread(e, "archived for board")
        t_deleted = make_thread(e, "deleted for board")
        e.endpoints.shelf.archive(t_archived)
        e.endpoints.shelf.delete(t_deleted)
        answer = e.endpoints.handle(UID, {"op": "work.board"})
        board_ids = [c["id"] for c in answer["threads"]]
        assert t_normal in board_ids
        assert t_archived not in board_ids
        assert t_deleted not in board_ids
