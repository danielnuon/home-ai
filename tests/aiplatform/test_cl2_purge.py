"""Deleting a chat for good takes all of that chat, nothing else, and only when it may."""

import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from aiplatform.pipeline_engine.build_orders import BuildOrders
from aiplatform.pipeline_engine.chat_shelf import (
    NOT_A_CHAT,
    NOT_DELETED,
    WRITING,
    ChatShelf,
    ShelfError,
)
from aiplatform.pipeline_engine.file_box import FileBox
from aiplatform.pipeline_engine.later import LaterBox
from aiplatform.pipeline_engine.store import WorkStore

START = datetime(2026, 1, 1, 12, tzinfo=UTC)

# Every column that points to a chat, a session or a turn. A new one here means `purge` has to be
# taught about its table first: delete the rows, or unlink them, inside the same transaction.
HANDLED = {
    ("chat_file_turns", "turn_id"),
    ("chat_files", "thread_id"),
    ("chat_shelf", "thread_id"),
    ("ideas", "thread_id"),
    ("later_messages", "thread_id"),
    ("routes", "thread_id"),
    ("sessions", "thread_id"),
    ("tasks", "thread_id"),
    ("thread_events", "session_id"),
    ("thread_events", "thread_id"),
    ("thread_summaries", "thread_id"),
    ("thread_summaries", "upto_turn"),
    ("threads", "parent_thread"),
    ("turns", "parent_id"),
    ("turns", "session_id"),
    ("turns", "thread_id"),
}


class Desk:
    """A store with every table that knows about chats, a clock to move and a shelf."""

    def __init__(self, path: str = ":memory:") -> None:
        """Open the database at ``path`` with every table made."""
        self.now = START
        self.writing: set[str] = set()
        self.unindexed: list[str] = []
        conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.store = WorkStore(conn, lambda: self.now)
        LaterBox(conn, self.store.lock, self.store.clock)
        FileBox(self.store)
        BuildOrders(conn, self.store.lock, self.store.clock)
        self.shelf = ChatShelf(self.store, self.writing.__contains__, self.unindexed.append)

    def chat(self, word: str, **options: object) -> str:
        """A chat with ``word`` in every place a chat keeps words."""
        store = self.store
        chat = store.open_thread("atlas", f"title {word}", **options)
        first = store.lead_session(chat, "full", "web")
        asked = store.add_turn(first, None, "owner", f"asked {word}")
        answer = store.add_turn(first, asked.id, "lead", f"answer {word}")
        store.add_turn(first, asked.id, "tool", f"tool {word}", tool="files.read")
        store.set_session(first["id"], "running", cause=f"cause {word}", actor="owner")
        second = store.lead_session(chat, "summary", "web")
        store.add_turn(second, asked.id, "lead", f"again {word}")
        store.save_summary(chat, "full", f"summary {word}", answer.id)
        self.run(
            "INSERT INTO later_messages (id, thread_id, text, created) VALUES (?, ?, ?, ?)",
            (f"L-{chat}", chat, f"later {word}", store.now()),
        )
        for state in ("open", "sent"):
            self.order(chat, state, word if state == "open" else "kept request")
        return chat

    def order(self, chat: str, state: str, text: str) -> None:
        """One request to the build, made in ``chat``."""
        key = f"{state}-{chat}"
        row = (key, "new", text, text, key, chat, key, 0, state, self.store.now(), None)
        self.run(f"INSERT INTO build_orders VALUES ({', '.join('?' * len(row))})", row)

    def run(self, sql: str, values: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
        """The rows one statement answers."""
        return [tuple(row) for row in self.store.conn.execute(sql, values)]

    def tables(self) -> list[str]:
        """Every table's name."""
        return [
            str(name) for (name,) in self.run("SELECT name FROM sqlite_master WHERE type='table'")
        ]

    def rows(self, without: str = "") -> dict[str, list[tuple[object, ...]]]:
        """Every row of every table, leaving out those that name ``without``."""
        return {
            table: [row for row in self.run(f"SELECT * FROM {table}") if without not in row]
            for table in self.tables()
            if table != "sqlite_sequence"
        }

    def words(self) -> str:
        """Every value in the database, as one text."""
        return repr(self.rows())


@pytest.fixture
def desk() -> Desk:
    """An empty desk."""
    return Desk()


def test_one_chat_goes_and_nothing_else_changes(desk: Desk) -> None:
    """The purged chat's words are nowhere; every other row is as it was."""
    gone, kept = desk.chat("word-a"), desk.chat("word-b")
    desk.shelf.pin(kept, pinned=True)
    desk.shelf.delete(gone)
    before = desk.rows(without=gone)
    desk.shelf.purge(gone)
    assert "word-a" not in desk.words()
    after = desk.rows(without=gone)
    assert after == before
    assert after["turns"]
    assert desk.unindexed == [gone, gone]  # once when it was deleted, once when it went for good
    assert desk.run("PRAGMA foreign_key_check") == []


def test_only_a_request_that_was_sent_stays(desk: Desk) -> None:
    """The record of work the Owner sent outlives its chat; a card nobody sent doesn't."""
    chat = desk.chat("word-a")
    desk.shelf.delete(chat)
    desk.shelf.purge(chat)
    assert desk.run("SELECT state, text FROM build_orders") == [("sent", "kept request")]


def test_it_works_before_there_are_requests_to_the_build(desk: Desk) -> None:
    """An engine without that part has no such table."""
    chat = desk.chat("word-a")
    desk.run("DROP TABLE build_orders")
    desk.shelf.delete(chat)
    desk.shelf.purge(chat)
    assert desk.store.thread(chat) is None


def test_every_table_that_knows_chats_is_handled(desk: Desk) -> None:
    """A table added later can't keep a deleted chat's words, or block the deletion, unseen."""
    found = {
        (table, str(key[3]))
        for table in desk.tables()
        for key in desk.run(f"PRAGMA foreign_key_list({table})")
        if key[2] in {"threads", "sessions", "turns"}
    }
    assert found == HANDLED, "handle the new table in ChatShelf.purge, then add it to HANDLED"
    loose = {
        table
        for table in desk.tables()
        for column in desk.run(f"PRAGMA table_info({table})")
        if column[1] in {"thread_id", "turn_id", "session_id"} and (table, column[1]) not in HANDLED
    }
    # owner_commands is the audit of commands, by session; build_orders has its own rule.
    assert loose == {"build_orders", "owner_commands", "tasks"}


def test_the_words_leave_the_files(tmp_path: Path) -> None:
    """Neither the database nor its write-ahead file still holds them."""
    desk = Desk(str(tmp_path / "tasks.db"))
    desk.run("PRAGMA journal_mode = WAL")
    chat = desk.chat("word-a")
    desk.chat("word-b")
    files = [tmp_path / "tasks.db", tmp_path / "tasks.db-wal"]
    assert any(b"word-a" in file.read_bytes() for file in files)
    desk.shelf.delete(chat)
    desk.shelf.purge(chat)
    assert not any(b"word-a" in file.read_bytes() for file in files)
    assert any(b"word-b" in file.read_bytes() for file in files)


def test_what_came_from_the_chat_stays_unlinked(desk: Desk) -> None:
    """A branch and the work that named the chat stay; only the link goes."""
    chat = desk.chat("word-a")
    branch = desk.store.open_thread("atlas", "branch", parent_thread=chat)
    now = desk.store.now()
    desk.run(
        "INSERT INTO routes (id, message_sha256, source, decision, thread_id, time)"
        " VALUES ('R-1', 'x', 'web_chat', 'proceed', ?, ?)",
        (chat, now),
    )
    desk.run(
        "INSERT INTO ideas (id, slug, thread_id, state, data_class, created, updated)"
        " VALUES ('I-1', 'slug', ?, 'open', 'public', ?, ?)",
        (chat, now, now),
    )
    desk.run(
        "INSERT INTO tasks (id, parent, role, state, tokens_used, usd_used, thread_id)"
        " VALUES ('T-1', 'T-0', 'coder', 'idle', 0, 0, ?)",
        (chat,),
    )
    desk.shelf.delete(chat)
    desk.shelf.purge(chat)
    assert desk.run("SELECT id, parent_thread FROM threads") == [(branch, None)]
    for table, row in (("routes", "R-1"), ("ideas", "I-1"), ("tasks", "T-1")):
        assert desk.run(f"SELECT id, thread_id FROM {table}") == [(row, None)]


def _refused(desk: Desk, chat: str, words: str) -> None:
    """Purging is refused in these words and changes nothing, in the search neither."""
    before, unindexed = desk.words(), list(desk.unindexed)
    with pytest.raises(ShelfError) as refusal:
        desk.shelf.purge(chat)
    assert str(refusal.value) == words
    assert desk.words() == before
    assert desk.unindexed == unindexed


def test_refusals(desk: Desk) -> None:
    """Only a deleted or expired chat goes, and never while a reply is being written."""
    chat = desk.chat("word-a")
    _refused(desk, chat, NOT_DELETED)
    desk.shelf.archive(chat)
    _refused(desk, chat, NOT_DELETED)
    _refused(desk, desk.chat("word-b", kind="case"), NOT_A_CHAT)
    desk.shelf.delete(chat)
    desk.writing.add(chat)
    _refused(desk, chat, WRITING)
    with pytest.raises(KeyError):
        desk.shelf.purge("TH-NONE")


@pytest.mark.parametrize("change", ["reply", "put back"])
def test_a_change_meanwhile_is_seen(desk: Desk, change: str) -> None:
    """A reply that starts, or a chat put back, while the search lets go of it stops the purge."""
    chat = desk.chat("word-a")
    desk.shelf.delete(chat)

    def meanwhile(thread_id: str) -> None:
        if change == "reply":
            desk.writing.add(thread_id)
        else:
            desk.shelf.put_back(thread_id)

    desk.shelf.unindex = meanwhile
    with pytest.raises(ShelfError) as refusal:
        desk.shelf.purge(chat)
    assert str(refusal.value) == (WRITING if change == "reply" else NOT_DELETED)
    assert "answer word-a" in desk.words()
    assert not desk.store.conn.in_transaction


def test_a_failure_leaves_the_whole_chat(desk: Desk) -> None:
    """The last statement fails: every row is back and the store still works."""
    chat = desk.chat("word-a")
    desk.shelf.delete(chat)
    desk.run("CREATE TRIGGER no BEFORE DELETE ON threads BEGIN SELECT RAISE(ABORT, 'no'); END")
    before = desk.rows()
    with pytest.raises(sqlite3.IntegrityError):
        desk.shelf.purge(chat)
    assert desk.rows() == before
    desk.run("DROP TRIGGER no")
    desk.shelf.purge(chat)
    assert desk.store.thread(chat) is None


def test_the_search_lets_go_first_and_without_the_lock(desk: Desk) -> None:
    """The search takes its own lock before the store's, so holding the store's would deadlock."""
    chat = desk.chat("word-a")
    desk.shelf.delete(chat)
    seen: list[bool] = []

    def unindex(thread_id: str) -> None:
        def look() -> None:
            if desk.store.lock.acquire(timeout=2):
                seen.append(desk.store.thread(thread_id) is not None)
                desk.store.lock.release()

        other = threading.Thread(target=look)
        other.start()
        other.join()

    desk.shelf.unindex = unindex
    desk.shelf.purge(chat)
    assert seen == [True]


@pytest.mark.parametrize(
    ("temporary", "deleted_after", "gone_after"),
    [
        (False, None, None),
        (False, timedelta(0), timedelta(days=30)),
        (True, None, timedelta(hours=24)),
        (True, timedelta(hours=1), timedelta(hours=24)),
    ],
)
def test_when_a_chat_is_due(
    desk: Desk, temporary: bool, deleted_after: timedelta | None, gone_after: timedelta | None
) -> None:
    """30 days after deleting, or 24 hours after a temporary chat began: the earlier, on the dot."""
    chat = desk.chat("word-a", temporary=temporary)
    if deleted_after is not None:
        desk.now = START + deleted_after
        desk.shelf.delete(chat)
    thread = desk.store.thread(chat)
    assert thread is not None
    if gone_after is None:
        desk.shelf.archive(chat)
        desk.now = START + timedelta(days=4000)
        assert desk.shelf.gone_at(thread) is None
        assert not desk.shelf.due(thread)
        return
    assert desk.shelf.gone_at(thread) == START + gone_after
    desk.now = START + gone_after - timedelta(seconds=1)
    assert not desk.shelf.due(thread)
    desk.now = START + gone_after
    assert desk.shelf.due(thread)


def test_talking_on_does_not_keep_a_temporary_chat_but_keeping_it_does(desk: Desk) -> None:
    """The time counts from when it was made; one the Owner kept has no end."""
    talked, kept = desk.chat("a", temporary=True), desk.chat("b", temporary=True)
    desk.store.set_thread(kept, temporary=0)
    desk.now = START + timedelta(hours=23)
    desk.store.add_turn(desk.store.lead_session(talked, "full", "web"), None, "owner", "on")
    desk.now = START + timedelta(hours=24)
    assert desk.shelf.sweep() == [talked]
    assert desk.store.thread(kept) is not None


def test_the_sweep_goes_on_past_a_busy_chat(desk: Desk) -> None:
    """A chat that can't go now is taken the next time; one that isn't due is never touched."""
    first, busy, last = (desk.chat(word, temporary=True) for word in "abc")
    case, normal = desk.chat("d", temporary=True, kind="case"), desk.chat("e")
    desk.now = START + timedelta(hours=24)
    desk.writing.add(busy)
    assert set(desk.shelf.sweep()) == {first, last}
    desk.writing.clear()
    assert desk.shelf.sweep() == [busy]
    assert {str(row[0]) for row in desk.run("SELECT id FROM threads")} == {case, normal}


def test_a_database_error_stops_only_its_own_chat(
    desk: Desk, caplog: pytest.LogCaptureFixture
) -> None:
    """The other chats still go; the log names the kind of error and no word of the chat."""
    chats = [desk.chat(word, temporary=True) for word in ("word-a", "word-b", "word-c")]
    # The newest is swept first, so the one that fails stands before the others.
    desk.now = START + timedelta(hours=1)
    bad = chats[0]
    desk.store.add_turn(desk.store.lead_session(bad, "full", "web"), None, "owner", "word-a")
    desk.run(
        f"CREATE TRIGGER no BEFORE DELETE ON threads WHEN old.id = '{bad}'"
        " BEGIN SELECT RAISE(ABORT, 'word-a'); END"
    )
    desk.now = START + timedelta(hours=24)
    assert desk.store.threads()[0]["id"] == bad
    assert set(desk.shelf.sweep()) == set(chats[1:])
    assert "answer word-a" in desk.words()
    assert "IntegrityError" in caplog.text
    assert "word-a" not in caplog.text


def test_the_sweep_does_not_hide_a_fault(desk: Desk) -> None:
    """Anything but a refusal is raised."""

    def broken(_thread_id: str) -> None:
        raise OSError("disk")

    desk.chat("a", temporary=True)
    desk.now = START + timedelta(hours=24)
    desk.shelf.unindex = broken
    with pytest.raises(OSError, match="disk"):
        desk.shelf.sweep()
