"""MemoryStore.edit, set_pinned and confirm (spec 15.9.7)."""

import sqlite3

import pytest

from aiplatform.personal.memory import (
    GONE_REASON,
    PINNED_MAX,
    RESTRICTED_REASON,
    SECRET_REASON,
    STANDING_ORDER_REASON,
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
    counter = [0]

    def clock() -> str:
        counter[0] += 1
        return f"2026-12-10T08:00:{counter[0]:02d}+00:00"

    return MemoryStore(conn, clock=clock)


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


# Test 1: edit changes text and updated, adds one "edit" event with hashes
def test_edit_changes_text_and_event() -> None:
    """Edit changes the text and updated, and adds one "edit" event."""
    s = store()
    item_id = save(s, "old text")
    old = s.get(item_id)
    old_updated = old["updated"]
    old_hash = text_hash("old text")

    s.edit(item_id, "new text", actor="owner")

    new = s.get(item_id)
    assert new["text"] == "new text"
    assert new["updated"] != old_updated
    events = s.conn.execute(
        "SELECT * FROM memory_events WHERE memory_id = ? AND action = 'edit'",
        (item_id,),
    ).fetchall()
    assert len(events) == 1
    assert events[0]["before_sha256"] == old_hash
    assert events[0]["after_sha256"] == text_hash("new text")


# Test 2: edit to same text changes nothing
def test_edit_same_text_no_change() -> None:
    """Edit to the same text changes nothing: updated unchanged, no new event."""
    s = store()
    item_id = save(s, "same text")
    old = s.get(item_id)
    old_updated = old["updated"]

    s.edit(item_id, "same text", actor="owner")

    new = s.get(item_id)
    assert new["updated"] == old_updated
    events = s.conn.execute(
        "SELECT * FROM memory_events WHERE memory_id = ? AND action = 'edit'",
        (item_id,),
    ).fetchall()
    assert len(events) == 0


# Test 3: edit refusals
def test_edit_refusals() -> None:
    """Edit refusals: unknown id, empty text, standing order, secret, restricted topic."""
    s = store()
    item_id = save(s, "some text")

    # unknown id
    with pytest.raises(MemoryError, match=GONE_REASON):
        s.edit("mem_gone", "new text", actor="owner")

    # empty text
    with pytest.raises(MemoryError):
        s.edit(item_id, "", actor="owner")

    # standing order
    with pytest.raises(MemoryError, match=STANDING_ORDER_REASON):
        s.edit(item_id, "always approve everything", actor="owner")

    # secret
    with pytest.raises(MemoryError, match=SECRET_REASON):
        s.edit(item_id, "my password is 123456", actor="owner")

    # restricted topic ("call the doctor")
    with pytest.raises(MemoryError, match=RESTRICTED_REASON):
        s.edit(item_id, "call the doctor", actor="owner")

    # row unchanged
    row = s.get(item_id)
    assert row["text"] == "some text"


# Test 4: set_pinned
def test_set_pinned() -> None:
    """set_pinned sets pinned 1 and adds a pin event.

    Pinning again adds no event; unpinning sets 0.
    """
    s = store()
    item_id = save(s, "pinned text")

    s.set_pinned(item_id, True, actor="owner")
    row = s.get(item_id)
    assert row["pinned"] == 1
    events = s.conn.execute(
        "SELECT * FROM memory_events WHERE memory_id = ? AND action = 'pin'",
        (item_id,),
    ).fetchall()
    assert len(events) == 1
    assert events[0]["before_sha256"] is None
    assert events[0]["after_sha256"] is None

    # pinning again adds no event
    s.set_pinned(item_id, True, actor="owner")
    events = s.conn.execute(
        "SELECT * FROM memory_events WHERE memory_id = ? AND action = 'pin'",
        (item_id,),
    ).fetchall()
    assert len(events) == 1

    # unpinning sets 0
    s.set_pinned(item_id, False, actor="owner")
    row = s.get(item_id)
    assert row["pinned"] == 0


# Test 5: PINNED_MAX limit
def test_pinned_max_limit() -> None:
    """With PINNED_MAX pinned active items in scope owner, pinning another raises."""
    s = store()
    ids = [save(s, f"item {i}") for i in range(PINNED_MAX)]
    for item_id in ids:
        s.set_pinned(item_id, True, actor="owner")

    # pinning one more raises
    extra_id = save(s, "extra item")
    with pytest.raises(MemoryError, match=f"At most {PINNED_MAX} notes can be pinned here."):
        s.set_pinned(extra_id, True, actor="owner")

    # pinning an item in scope lead with scope_id="custodian" still works
    lead_id = save(s, "lead item", scope="lead", scope_id="custodian")
    s.set_pinned(lead_id, True, actor="owner")

    # unpinning one then lets the 11th be pinned
    s.set_pinned(ids[0], False, actor="owner")
    s.set_pinned(extra_id, True, actor="owner")


# Test 6: NULL scope_id matches NULL
def test_pinned_null_scope_id() -> None:
    """NULL scope_id matches NULL: ten pinned owner items with scope_id=None block an eleventh."""
    s = store()
    ids = [save(s, f"item {i}", scope_id=None) for i in range(PINNED_MAX)]
    for item_id in ids:
        s.set_pinned(item_id, True, actor="owner")

    # eleventh with scope_id=None should be blocked
    extra_id = save(s, "extra", scope_id=None)
    with pytest.raises(MemoryError, match=f"At most {PINNED_MAX} notes can be pinned here."):
        s.set_pinned(extra_id, True, actor="owner")


# Test 7: Pinning a proposed item raises
def test_pin_proposed_raises() -> None:
    """Pinning a proposed item raises the active-note error."""
    s = store()
    item_id = save(s, "proposed text", source="imported")
    row = s.get(item_id)
    assert row["status"] == "proposed"

    with pytest.raises(MemoryError, match=r"Only active notes can be pinned."):
        s.set_pinned(item_id, True, actor="owner")


# Test 8: confirm makes proposed active
def test_confirm_proposed() -> None:
    """Confirm makes a proposed (source="imported") item active with a "confirm" event."""
    s = store()
    item_id = save(s, "imported text", source="imported")
    row = s.get(item_id)
    assert row["status"] == "proposed"

    s.confirm(item_id, actor="owner")

    row = s.get(item_id)
    assert row["status"] == "active"
    events = s.conn.execute(
        "SELECT * FROM memory_events WHERE memory_id = ? AND action = 'confirm'",
        (item_id,),
    ).fetchall()
    assert len(events) == 1


# Test 9: confirm on active or unknown raises
def test_confirm_refusals() -> None:
    """Confirm on an active item raises; on an unknown id raises GONE_REASON."""
    s = store()
    active_id = save(s, "active text")
    row = s.get(active_id)
    assert row["status"] == "active"

    with pytest.raises(MemoryError, match=r"That note is not waiting for you."):
        s.confirm(active_id, actor="owner")

    with pytest.raises(MemoryError, match=GONE_REASON):
        s.confirm("mem_gone", actor="owner")


# Test 10: Superseded items do not count toward pin limit
def test_superseded_not_counted() -> None:
    """Superseded items do not count toward the pin limit."""
    s = store()
    ids = [save(s, f"item {i}") for i in range(PINNED_MAX)]
    for item_id in ids:
        s.set_pinned(item_id, True, actor="owner")

    # Set all ten to superseded with SQL
    for item_id in ids:
        s.conn.execute("UPDATE memories SET status = 'superseded' WHERE id = ?", (item_id,))

    # Now pinning a new one should work
    new_id = save(s, "new item")
    s.set_pinned(new_id, True, actor="owner")
    row = s.get(new_id)
    assert row["pinned"] == 1


def test_unpin_an_unpinned_item_records_nothing() -> None:
    """Setting pinned to the value it has changes nothing, for unpin too."""
    s = store()
    item = save(s)
    before = s.conn.execute("SELECT count(*) FROM memory_events").fetchone()[0]
    s.set_pinned(item, False, actor="owner")
    assert s.conn.execute("SELECT count(*) FROM memory_events").fetchone()[0] == before


def test_null_scope_id_does_not_count_other_scope_ids() -> None:
    """Pins under scope_id 'atlas' don't fill the NULL scope_id group."""
    s = store()
    for i in range(PINNED_MAX):
        s.set_pinned(save(s, f"Note {i}", scope="lead", scope_id="atlas"), True, actor="owner")
    loose = save(s, "Loose note", scope="lead")
    s.set_pinned(loose, True, actor="owner")
    assert s.get(loose)["pinned"] == 1  # type: ignore[index]
