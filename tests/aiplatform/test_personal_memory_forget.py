"""MemoryStore.forget and restore: forget, undo within 10 minutes, and edge cases (spec 15.9.7)."""

import sqlite3

import pytest

from aiplatform.personal.memory import (
    GONE_REASON,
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
    kw: dict = {
        "scope": "owner",
        "kind": "preference",
        "source": "owner_said",
        "principal": "me",
    }
    kw |= {"actor": "owner"} | over
    return s.save(text, **kw)


def test_forget_deletes_row_and_returns_it() -> None:
    """Test 1: forget deletes the row and returns it with forgotten_at; get(id) is None."""
    s = store()
    item_id = save(s)
    forgotten = s.forget(item_id, actor="owner")
    assert forgotten["id"] == item_id
    assert "forgotten_at" in forgotten
    assert forgotten["text"] == "Likes window seats"
    assert s.get(item_id) is None


def test_forget_event_has_hash_only() -> None:
    """Test 2: forget event has before_sha256 = text hash, after_sha256 NULL, no text anywhere."""
    s = store()
    item_id = save(s)
    s.forget(item_id, actor="owner")
    events = s.conn.execute("SELECT * FROM memory_events").fetchall()
    forget_event = next(e for e in events if e["action"] == "forget")
    assert forget_event["before_sha256"] == text_hash("Likes window seats")
    assert forget_event["after_sha256"] is None
    # Check every column of every row for the text
    for row in events:
        d = dict(row)
        for col in d:
            val = d[col]
            if val is not None:
                assert "Likes window seats" not in str(val)


def test_forget_unknown_id_raises() -> None:
    """Test 3: forget on an unknown id raises GONE_REASON."""
    s = store()
    with pytest.raises(MemoryError, match=GONE_REASON):
        s.forget("mem_nonexistent", actor="owner")


def test_forget_superseded_item_clears_pointer() -> None:
    """Test 4: Forgetting an item that another item supersedes works, supersedes_id is NULL."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('me', 'D', 'self')"
    )
    conn.execute("PRAGMA foreign_keys = ON")
    s = MemoryStore(conn, clock=lambda: NOW)
    item1 = save(s, text="Old note")
    item2 = save(s, text="New note")
    conn.execute(
        "UPDATE memories SET supersedes_id = ? WHERE id = ?",
        (item1, item2),
    )
    forgotten = s.forget(item1, actor="owner")
    assert forgotten["id"] == item1
    row2 = s.get(item2)
    assert row2 is not None
    assert row2["supersedes_id"] is None


def test_restore_within_10_minutes() -> None:
    """Test 5: restore 9 minutes 59 seconds after puts the row back with every column equal."""
    now = ["2026-12-10T08:00:00+00:00"]
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('me', 'D', 'self')"
    )
    s = MemoryStore(conn, clock=lambda: now[0])
    item_id = save(s, text="  Likes window seats ", scope="lead", scope_id="atlas", domain="travel")
    forgotten = s.forget(item_id, actor="owner")
    now[0] = "2026-12-10T08:09:59+00:00"
    s.restore(forgotten, actor="owner")
    restored = s.get(item_id)
    assert restored is not None
    assert restored["text"] == "Likes window seats"
    assert restored["scope"] == "lead"
    assert restored["scope_id"] == "atlas"
    assert restored["domain"] == "travel"
    assert restored["status"] == "active"
    assert restored["pinned"] == 0
    assert restored["use_count"] == 0
    events = s.conn.execute("SELECT * FROM memory_events").fetchall()
    save_event = next(e for e in events if e["action"] == "save")
    assert save_event["before_sha256"] is None
    assert save_event["after_sha256"] == text_hash("Likes window seats")


def test_restore_too_late() -> None:
    """Test 6: restore at exactly 10 minutes and at 11 minutes raises the late error."""
    now = ["2026-12-10T08:00:00+00:00"]
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('me', 'D', 'self')"
    )
    s = MemoryStore(conn, clock=lambda: now[0])
    item_id = save(s)
    forgotten = s.forget(item_id, actor="owner")
    for later in ["2026-12-10T08:10:00+00:00", "2026-12-10T08:11:00+00:00"]:
        now[0] = later
        with pytest.raises(MemoryError, match=r"Too late to undo: that note is gone."):
            s.restore(forgotten, actor="owner")


def test_restore_twice_raises() -> None:
    """Test 7: restore twice raises 'That note is already back.' the second time."""
    now = ["2026-12-10T08:00:00+00:00"]
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('me', 'D', 'self')"
    )
    s = MemoryStore(conn, clock=lambda: now[0])
    item_id = save(s)
    forgotten = s.forget(item_id, actor="owner")
    now[0] = "2026-12-10T08:05:00+00:00"
    s.restore(forgotten, actor="owner")
    with pytest.raises(MemoryError, match=r"That note is already back."):
        s.restore(forgotten, actor="owner")


def test_restore_different_offset() -> None:
    """Test 8: restore of a row whose forgotten_at has a different offset works."""
    now = ["2026-12-10T08:05:00+00:00"]
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('me', 'D', 'self')"
    )
    s = MemoryStore(conn, clock=lambda: now[0])
    item_id = save(s)
    forgotten = s.forget(item_id, actor="owner")
    # Replace forgotten_at with a different offset that is the same instant (08:00 UTC)
    forgotten["forgotten_at"] = "2026-12-10T00:00:00-08:00"
    s.restore(forgotten, actor="owner")
    restored = s.get(item_id)
    assert restored is not None
    assert restored["text"] == "Likes window seats"


def test_forget_restore_in_items() -> None:
    """Test 9: After forget then restore, items() lists the item again."""
    now = ["2026-12-10T08:00:00+00:00"]
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('me', 'D', 'self')"
    )
    s = MemoryStore(conn, clock=lambda: now[0])
    item_id = save(s)
    forgotten = s.forget(item_id, actor="owner")
    assert s.items() == []
    now[0] = "2026-12-10T08:05:00+00:00"
    s.restore(forgotten, actor="owner")
    items = s.items()
    ids = [i["id"] for i in items]
    assert item_id in ids


def test_restore_brings_back_every_column_and_logs_a_save() -> None:
    """A restored row equals the forgotten one, last_used and use_count included."""
    s = store()
    item_id = save(s)
    s.conn.execute(
        "UPDATE memories SET last_used = ?, use_count = 3, pinned = 1 WHERE id = ?",
        ("2026-12-09T10:00:00+00:00", item_id),
    )
    before = s.get(item_id)
    forgotten = s.forget(item_id, actor="owner")
    s.restore(forgotten, actor="brain")
    assert s.get(item_id) == before
    last = s.conn.execute("SELECT * FROM memory_events ORDER BY id DESC LIMIT 1").fetchone()
    assert (last["memory_id"], last["action"], last["actor"]) == (item_id, "save", "brain")
    assert last["after_sha256"] == text_hash("Likes window seats")
