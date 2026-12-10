"""MemoryStore.save: checks, restricted refusals, row and event (spec 15.9)."""

import sqlite3

import pytest

from aiplatform.personal.memory import (
    RESTRICTED_REASON,
    SECRET_REASON,
    MemoryError,
    MemoryStore,
    text_hash,
)
from aiplatform.personal.store import migrate

NOW = "2026-12-10T08:00:00+00:00"


def store() -> MemoryStore:
    """An in-memory store with a self principal and a parent."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('me', 'D', 'self')"
    )
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('p2', 'P', 'parent')"
    )
    return MemoryStore(conn, clock=lambda: NOW)


def save(s: MemoryStore, text: str = "  Likes window seats ", **over: object) -> str:
    """Save with defaults."""
    kw: dict = {"scope": "owner", "kind": "preference", "source": "owner_said", "principal": "me"}
    kw |= {"actor": "owner"} | over
    return s.save(text, **kw)


def test_saves_the_row_and_one_event() -> None:
    """The stored row carries every field and the event hashes the stripped text."""
    s = store()
    item = save(
        s, scope="lead", scope_id="atlas", domain="travel", thread_id="TH-9", message_sha256="ab"
    )
    assert item.startswith("mem_")
    got = s.get(item)
    assert got is not None
    assert (got["text"], got["scope"], got["scope_id"], got["domain"]) == (
        "Likes window seats",
        "lead",
        "atlas",
        "travel",
    )
    assert (got["kind"], got["source"], got["status"], got["principal"]) == (
        "preference",
        "owner_said",
        "active",
        "me",
    )
    assert (got["source_thread_id"], got["source_message_sha256"]) == ("TH-9", "ab")
    assert (got["created"], got["updated"], got["pinned"], got["use_count"]) == (NOW, NOW, 0, 0)
    events = s.conn.execute("SELECT * FROM memory_events").fetchall()
    assert [
        (e["memory_id"], e["action"], e["before_sha256"], e["after_sha256"]) for e in events
    ] == [(item, "save", None, text_hash("Likes window seats"))]
    assert (events[0]["actor"], events[0]["thread_id"], events[0]["time"]) == ("owner", "TH-9", NOW)


def test_imported_items_wait_as_proposed_and_log_import() -> None:
    """An imported item is proposed; its event is import."""
    s = store()
    item = save(s, source="imported")
    assert s.get(item)["status"] == "proposed"  # type: ignore[index]
    assert s.conn.execute("SELECT action FROM memory_events").fetchone()[0] == "import"


@pytest.mark.parametrize(
    ("text", "over"),
    [
        ("Prefers aisle seats", {"domain": "health"}),
        ("Sees the doctor monthly", {}),
        ("Likes tea", {"principal": "p2"}),
        ("Likes tea", {"principal": "nobody"}),
    ],
)
def test_restricted_is_refused_and_nothing_is_written(text: str, over: dict) -> None:
    """Restricted domain, text or a non-self principal is refused before any write."""
    s = store()
    with pytest.raises(MemoryError, match=RESTRICTED_REASON):
        save(s, text, **over)
    assert s.conn.execute("SELECT count(*) FROM memories").fetchone()[0] == 0
    assert s.conn.execute("SELECT count(*) FROM memory_events").fetchone()[0] == 0


def test_text_checks_run_first_and_unknown_source_is_refused() -> None:
    """check_text refuses first; an unknown source is named."""
    s = store()
    with pytest.raises(MemoryError, match=SECRET_REASON):
        save(s, "password is hunter2", principal="p2")
    with pytest.raises(MemoryError, match="unknown source: rumour"):
        save(s, source="rumour")


def test_bad_scope_fails_in_sqlite() -> None:
    """A scope outside the schema's list propagates the IntegrityError."""
    with pytest.raises(sqlite3.IntegrityError):
        save(store(), scope="galaxy")
