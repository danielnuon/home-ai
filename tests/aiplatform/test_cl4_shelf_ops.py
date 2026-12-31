"""ShelfOps: rename, pin, archive, put_back, delete, purge, sweep."""

import sqlite3
import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from aiplatform.pipeline_engine.chat_shelf import (
    NOT_A_CHAT,
    NOT_DELETED,
    TITLE_CHARS,
    ChatShelf,
    ShelfError,
)
from aiplatform.pipeline_engine.endpoints import EndpointError
from aiplatform.pipeline_engine.shelf_ops import ShelfOps
from aiplatform.pipeline_engine.standin import AuditList
from aiplatform.pipeline_engine.store import WorkStore


class Clock:
    """A clock the test can move."""

    def __init__(self, start: datetime = datetime(2026, 1, 1, 12, tzinfo=UTC)) -> None:
        """Start at the given time."""
        self.now = start

    def __call__(self) -> datetime:
        """Return the current time."""
        return self.now

    def advance(self, hours: float = 0, minutes: float = 0, seconds: float = 0) -> None:
        """Move the clock forward."""
        self.now = self.now + timedelta(hours=hours, minutes=minutes, seconds=seconds)


def make_shelf_ops(
    clock: Clock | None = None,
    halt_list: list[str] | None = None,
    reindex_list: list[str] | None = None,
) -> tuple[ShelfOps, WorkStore, ChatShelf, list[str], list[str], AuditList]:
    """Create a ShelfOps with an in-memory store."""
    if clock is None:
        clock = Clock()
    if halt_list is None:
        halt_list = []
    if reindex_list is None:
        reindex_list = []
    audit = AuditList()
    conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
    store = WorkStore(conn, lambda: clock())
    shelf = ChatShelf(store, lambda _: False, lambda _: None)
    ops = ShelfOps(shelf, halt_list.append, reindex_list.append, audit)
    return ops, store, shelf, halt_list, reindex_list, audit


def _make_chat(
    store: WorkStore,
    lead: str = "owner",
    kind: str = "conversation",
    title: str = "Test Chat",
    temporary: bool = False,
    created_offset: timedelta = timedelta(0),
) -> str:
    """Create a chat thread in the store."""
    clock = store.clock
    now = clock()
    created = now - created_offset
    thread_id = f"TH-TEST-{uuid.uuid4().hex[:12]}"
    store.conn.execute(
        "INSERT INTO threads (id, kind, lead, data_class, principal, created, "
        "last_activity, opened_via, title, temporary, learn) VALUES "
        "(?,?,?,?,?,?,?,?,?,?,?)",
        (
            thread_id,
            kind,
            lead,
            "public",
            "owner",
            created.isoformat(),
            now.isoformat(),
            "chat",
            title,
            1 if temporary else 0,
            0,
        ),
    )
    return thread_id


class TestShelfOps:
    """Tests for ShelfOps."""

    def test_rename(self) -> None:
        """Rename changes the title and reindexes."""
        ops, store, _shelf, _halt_list, reindex_list, audit = make_shelf_ops()
        thread_id = _make_chat(store)
        result = ops.rename({"thread": thread_id, "lead": "owner", "title": "New Title"})
        assert result == {"thread_id": thread_id}
        assert len(reindex_list) == 1
        assert len(audit.events) == 1
        assert audit.events[0] == {
            "event": "owner_command",
            "command": "chat.rename",
            "thread": thread_id,
        }

    def test_rename_newlines_and_spaces(self) -> None:
        """A rename with newlines and double spaces is one line."""
        ops, store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        result = ops.rename({"thread": thread_id, "lead": "owner", "title": "  hello\n\nworld  "})
        assert result == {"thread_id": thread_id}
        thread = store.thread(thread_id)
        assert thread["title"] == "hello world"

    def test_rename_200_chars_becomes_title_chars(self) -> None:
        """200 characters become TITLE_CHARS."""
        ops, store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        long_title = "x" * 200
        result = ops.rename({"thread": thread_id, "lead": "owner", "title": long_title})
        assert result == {"thread_id": thread_id}
        thread = store.thread(thread_id)
        assert len(thread["title"]) == TITLE_CHARS

    def test_rename_empty_is_refused(self) -> None:
        """'  ' is refused with NO_TITLE and changes nothing."""
        ops, store, _shelf, _halt_list, _reindex_list, audit = make_shelf_ops()
        thread_id = _make_chat(store, title="Original")
        with pytest.raises(EndpointError) as exc:
            ops.rename({"thread": thread_id, "lead": "owner", "title": "  "})
        assert str(exc.value) == "Write a name first."
        thread = store.thread(thread_id)
        assert thread["title"] == "Original"
        assert len(audit.events) == 0

    def test_pin(self) -> None:
        """Pin works and answers the id."""
        ops, store, _shelf, _halt_list, _reindex_list, audit = make_shelf_ops()
        thread_id = _make_chat(store)
        result = ops.pin({"thread": thread_id, "lead": "owner", "pinned": True})
        assert result == {"thread_id": thread_id}
        assert len(audit.events) == 1

    def test_pin_false_string_refused(self) -> None:
        """chat.pin with 'false' is refused."""
        ops, store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        with pytest.raises(EndpointError) as exc:
            ops.pin({"thread": thread_id, "lead": "owner", "pinned": "false"})
        assert str(exc.value) == "Say whether to pin it."

    def test_pin_no_pinned_field_refused(self) -> None:
        """chat.pin without 'pinned' is refused."""
        ops, store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        with pytest.raises(EndpointError) as exc:
            ops.pin({"thread": thread_id, "lead": "owner"})
        assert str(exc.value) == "Say whether to pin it."

    def test_archive(self) -> None:
        """Archive works and answers the id."""
        ops, store, _shelf, _halt_list, _reindex_list, audit = make_shelf_ops()
        thread_id = _make_chat(store)
        result = ops.archive({"thread": thread_id, "lead": "owner"})
        assert result == {"thread_id": thread_id}
        assert len(audit.events) == 1

    def test_put_back(self) -> None:
        """Put back works and answers the id."""
        ops, store, shelf, _halt_list, reindex_list, audit = make_shelf_ops()
        thread_id = _make_chat(store)
        shelf.archive(thread_id)
        result = ops.put_back({"thread": thread_id, "lead": "owner"})
        assert result == {"thread_id": thread_id}
        assert len(reindex_list) == 1
        assert len(audit.events) == 1

    def test_delete(self) -> None:
        """Delete works, halts, and answers the id."""
        ops, store, _shelf, halt_list, _reindex_list, audit = make_shelf_ops()
        thread_id = _make_chat(store)
        result = ops.delete({"thread": thread_id, "lead": "owner"})
        assert result == {"thread_id": thread_id}
        assert len(halt_list) == 1
        assert halt_list[0] == thread_id
        assert len(audit.events) == 1

    def test_delete_non_chat(self) -> None:
        """Deleting a case is refused with NOT_A_CHAT, and nothing is halted."""
        ops, store, _shelf, halt_list, _reindex_list, audit = make_shelf_ops()
        thread_id = _make_chat(store, kind="case", title="Test Case")
        with pytest.raises(ShelfError) as exc:
            ops.delete({"thread": thread_id, "lead": "owner"})
        assert str(exc.value) == NOT_A_CHAT
        assert len(halt_list) == 0
        assert len(audit.events) == 0

    def test_purge_not_deleted(self) -> None:
        """Purge of a chat that isn't deleted is refused with NOT_DELETED."""
        ops, store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        with pytest.raises(EndpointError) as exc:
            ops.purge({"thread": thread_id, "lead": "owner"})
        assert str(exc.value) == NOT_DELETED

    def test_purge_archived_not_deleted(self) -> None:
        """Purge of an archived chat (not deleted) is refused with NOT_DELETED."""
        ops, store, shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        shelf.archive(thread_id)
        with pytest.raises(EndpointError) as exc:
            ops.purge({"thread": thread_id, "lead": "owner"})
        assert str(exc.value) == NOT_DELETED

    def test_purge_temporary_old(self) -> None:
        """Purge of a temporary chat older than 24 hours is refused with NOT_DELETED."""
        clock = Clock()
        ops, store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops(clock=clock)
        thread_id = _make_chat(store, temporary=True, created_offset=timedelta(hours=25))
        with pytest.raises(EndpointError) as exc:
            ops.purge({"thread": thread_id, "lead": "owner"})
        assert str(exc.value) == NOT_DELETED

    def test_purge_after_delete_works(self) -> None:
        """After delete, purge works once."""
        clock = Clock()
        ops, store, _shelf, _halt_list, _reindex_list, audit = make_shelf_ops(clock=clock)
        thread_id = _make_chat(store)
        ops.delete({"thread": thread_id, "lead": "owner"})
        result = ops.purge({"thread": thread_id, "lead": "owner"})
        assert result == {"thread_id": thread_id}
        assert len(audit.events) == 2

    def test_purge_after_delete_not_in_list(self) -> None:
        """After purge, the chat isn't in the list."""
        clock = Clock()
        ops, store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops(clock=clock)
        thread_id = _make_chat(store)
        ops.delete({"thread": thread_id, "lead": "owner"})
        ops.purge({"thread": thread_id, "lead": "owner"})
        assert store.thread(thread_id) is None

    def test_sweep_with_nothing_due(self) -> None:
        """With nothing due, sweep answers [] and leaves no events."""
        ops, store, _shelf, _halt_list, _reindex_list, audit = make_shelf_ops()
        _make_chat(store)
        fake = f"TH-FAKE-{threading.current_thread().ident}"
        result = ops.sweep({"thread": fake, "lead": "owner"})
        assert result == {"gone": []}
        assert len(audit.events) == 0

    def test_sweep_with_gone(self) -> None:
        """Sweep answers the ids that are gone and leaves one event for each."""
        clock = Clock()
        ops, store, _shelf, _halt_list, _reindex_list, audit = make_shelf_ops(clock=clock)
        thread_id = _make_chat(store, temporary=True, created_offset=timedelta(hours=25))
        ops.delete({"thread": thread_id, "lead": "owner"})
        clock.advance(hours=1)
        fake = f"TH-FAKE-{threading.current_thread().ident}"
        result = ops.sweep({"thread": fake, "lead": "owner"})
        assert thread_id in result["gone"]
        gone_events = [e for e in audit.events if e["event"] == "chat.gone"]
        assert len(gone_events) == 1
        assert gone_events[0]["thread"] == thread_id

    def test_unknown_thread_refused(self) -> None:
        """An unknown thread is refused by all six ops."""
        ops, _store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        unknown_id = f"TH-NONEXIST-{threading.current_thread().ident}"
        for op_name in ("rename", "pin", "archive", "put_back", "delete", "purge"):
            op = getattr(ops, op_name)
            with pytest.raises(EndpointError) as exc:
                op({"thread": unknown_id, "lead": "owner"})
            assert str(exc.value) == "That chat isn't in this list."

    def test_another_lead_thread_refused(self) -> None:
        """Another lead's thread is refused by all six ops."""
        ops, store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store, lead="other")
        for op_name in ("rename", "pin", "archive", "put_back", "delete", "purge"):
            op = getattr(ops, op_name)
            with pytest.raises(EndpointError) as exc:
                op({"thread": thread_id, "lead": "owner"})
            assert str(exc.value) == "That chat isn't in this list."

    def test_deleted_chat_refused_by_rename(self) -> None:
        """A deleted chat is refused by rename."""
        ops, store, shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        shelf.delete(thread_id)
        with pytest.raises(EndpointError) as exc:
            ops.rename({"thread": thread_id, "lead": "owner"})
        assert str(exc.value) == "That chat isn't in this list."

    def test_deleted_chat_refused_by_pin(self) -> None:
        """A deleted chat is refused by pin."""
        ops, store, shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        shelf.delete(thread_id)
        with pytest.raises(EndpointError) as exc:
            ops.pin({"thread": thread_id, "lead": "owner", "pinned": True})
        assert str(exc.value) == "That chat isn't in this list."

    def test_deleted_chat_refused_by_archive(self) -> None:
        """A deleted chat is refused by archive."""
        ops, store, shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        shelf.delete(thread_id)
        with pytest.raises(EndpointError) as exc:
            ops.archive({"thread": thread_id, "lead": "owner"})
        assert str(exc.value) == "That chat isn't in this list."

    def test_deleted_chat_refused_by_delete(self) -> None:
        """A deleted chat is refused by delete."""
        ops, store, shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        shelf.delete(thread_id)
        with pytest.raises(EndpointError) as exc:
            ops.delete({"thread": thread_id, "lead": "owner"})
        assert str(exc.value) == "That chat isn't in this list."

    def test_deleted_chat_accepted_by_put_back(self) -> None:
        """A deleted chat is accepted by put_back."""
        ops, store, shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        shelf.delete(thread_id)
        result = ops.put_back({"thread": thread_id, "lead": "owner"})
        assert result == {"thread_id": thread_id}

    def test_deleted_chat_accepted_by_purge(self) -> None:
        """A deleted chat is accepted by purge (after its time)."""
        clock = Clock()
        ops, store, shelf, _halt_list, _reindex_list, _audit = make_shelf_ops(clock=clock)
        thread_id = _make_chat(store, temporary=False, created_offset=timedelta(days=31))
        shelf.delete(thread_id)
        clock.advance(hours=1)
        result = ops.purge({"thread": thread_id, "lead": "owner"})
        assert result == {"thread_id": thread_id}

    def test_rename_no_title_refused(self) -> None:
        """Rename with empty title is refused with NO_TITLE."""
        ops, store, _shelf, _halt_list, _reindex_list, _audit = make_shelf_ops()
        thread_id = _make_chat(store)
        with pytest.raises(EndpointError) as exc:
            ops.rename({"thread": thread_id, "lead": "owner", "title": ""})
        assert str(exc.value) == "Write a name first."

    def test_sweep_leaves_one_event_per_gone(self) -> None:
        """Sweep leaves one audit event for each gone chat."""
        clock = Clock()
        ops, store, _shelf, _halt_list, _reindex_list, audit = make_shelf_ops(clock=clock)
        tid1 = _make_chat(store, temporary=True, created_offset=timedelta(hours=25))
        tid2 = _make_chat(store, temporary=True, created_offset=timedelta(hours=26))
        ops.delete({"thread": tid1, "lead": "owner"})
        ops.delete({"thread": tid2, "lead": "owner"})
        clock.advance(hours=1)
        fake = f"TH-FAKE-{threading.current_thread().ident}"
        result = ops.sweep({"thread": fake, "lead": "owner"})
        assert tid1 in result["gone"]
        assert tid2 in result["gone"]
        gone_events = [e for e in audit.events if e["event"] == "chat.gone"]
        assert len(gone_events) == 2


def test_every_op_through_ops_and_no_title_in_the_audit() -> None:
    """Brain reaches exactly seven ops; each does its work and names no title."""
    ops, store, shelf, _halts, _reindexed, audit = make_shelf_ops()
    served = ops.ops()
    thread_id = _make_chat(store, title="Zebra plan")
    ask = {"thread": thread_id, "lead": "owner"}
    assert served["chat.rename"](ask | {"title": "Quokka list"}) == {"thread_id": thread_id}
    assert store.thread(thread_id)["title"] == "Quokka list"
    assert served["chat.pin"](ask | {"pinned": True}) == {"thread_id": thread_id}
    assert shelf.state(thread_id).pinned
    assert served["chat.archive"](ask) == {"thread_id": thread_id}
    assert shelf.state(thread_id).archived_at is not None
    assert served["chat.put_back"](ask) == {"thread_id": thread_id}
    assert shelf.state(thread_id).archived_at is None
    assert served["chat.delete"](ask) == {"thread_id": thread_id}
    assert shelf.state(thread_id).deleted_at is not None
    assert served["chat.purge"](ask) == {"thread_id": thread_id}
    assert store.thread(thread_id) is None
    assert served["chat.sweep"]({}) == {"gone": []}
    done = ["rename", "pin", "archive", "put_back", "delete", "purge"]
    assert [event["command"] for event in audit.events] == [f"chat.{name}" for name in done]
    assert set(served) == {*(f"chat.{name}" for name in done), "chat.sweep"}
    assert "Zebra" not in str(audit.events)
    assert "Quokka" not in str(audit.events)


def test_ops_refuse_in_words_brain_can_show() -> None:
    """A refusal of the shelf comes out as the error Brain understands."""
    ops, store, _shelf, halts, _reindexed, audit = make_shelf_ops()
    thread_id = _make_chat(store, kind="case")
    with pytest.raises(EndpointError, match=NOT_A_CHAT):
        ops.ops()["chat.delete"]({"thread": thread_id, "lead": "owner"})
    assert halts == []
    assert audit.events == []


def test_deleted_temporary_chat_can_go_at_once() -> None:
    """Its 24 hours are up, but the Owner deleted it, so it may be removed now."""
    ops, store, _shelf, _halts, _reindexed, _audit = make_shelf_ops()
    thread_id = _make_chat(store, temporary=True, created_offset=timedelta(hours=25))
    ask = {"thread": thread_id, "lead": "owner"}
    ops.ops()["chat.delete"](ask)
    assert ops.ops()["chat.purge"](ask) == {"thread_id": thread_id}
    assert store.thread(thread_id) is None


def test_halt_sees_the_chat_already_deleted() -> None:
    """The reply is stopped after the mark, so nothing new can start in between."""
    _ops, store, shelf, _halts, _reindexed, audit = make_shelf_ops()
    seen: list[bool] = []

    def halt(thread_id: str) -> bool:
        seen.append(shelf.state(thread_id).deleted_at is not None)
        return True

    ops = ShelfOps(shelf, halt, lambda _thread_id: None, audit)
    ops.ops()["chat.delete"]({"thread": _make_chat(store), "lead": "owner"})
    assert seen == [True]
