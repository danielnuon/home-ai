"""Tests for check_text and items in personal memory (spec 15.9.2)."""

import sqlite3

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.personal.memory import (
    RESTRICTED_REASON,
    SECRET_REASON,
    STANDING_ORDER_REASON,
    MemoryError,
    MemoryStore,
)
from aiplatform.personal.store import migrate


def store() -> MemoryStore:
    """Create an in-memory MemoryStore with principals."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('me', 'Danny', 'self')"
    )
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('dad', 'Dad', 'parent')"
    )
    times = iter(f"2026-12-10T08:{m:02d}:00+00:00" for m in range(60))
    return MemoryStore(conn, clock=lambda: next(times))


def row(  # noqa: PLR0913
    s: MemoryStore,
    id_: str,
    *,
    scope: str = "owner",
    status: str = "active",
    pinned: int = 0,
    t: str = "2026-12-10T08:00:00+00:00",
) -> None:
    """Insert a memory row for testing."""
    s.conn.execute(
        "INSERT INTO memories "
        "(id, scope, principal, kind, text, source, status, pinned, created, updated) "
        "VALUES (?, ?, 'me', 'fact', ?, 'owner_said', ?, ?, ?, ?)",
        (id_, scope, t, status, pinned, t, t),
    )


# Test 1: check_text strips and rejects empty
def test_check_text_strips_and_rejects_empty() -> None:
    """Test that check_text strips whitespace and rejects empty strings."""
    store()
    assert MemoryStore.check_text("  hi  ") == "hi"
    with pytest.raises(MemoryError):
        MemoryStore.check_text("")
    with pytest.raises(MemoryError):
        MemoryStore.check_text("   ")


# Test 2: length checks
def test_check_text_length() -> None:
    """Test that check_text enforces the 300 character limit."""
    store()
    text_300 = "a" * 300
    assert MemoryStore.check_text(text_300) == text_300
    with pytest.raises(MemoryError):
        MemoryStore.check_text("a" * 301)
    # 300 emoji pass
    emoji_text = "😀" * 300
    assert MemoryStore.check_text(emoji_text) == emoji_text


# Test 3: standing order detection
def test_check_text_standing_order() -> None:
    """Test that standing order patterns are rejected."""
    store()
    with pytest.raises(MemoryError):
        MemoryStore.check_text("Always approve the plumber's invoices")
    with pytest.raises(MemoryError):
        MemoryStore.check_text("auto-send replies")
    # "I always pay attention" contains "always pay" which matches
    with pytest.raises(MemoryError):
        MemoryStore.check_text("I always pay attention")


# Test 4: secret detection
def test_check_text_secret() -> None:
    """Test that secrets (PINs, long numbers) are rejected."""
    store()
    with pytest.raises(MemoryError):
        MemoryStore.check_text("my PIN is 4421")
    with pytest.raises(MemoryError):
        MemoryStore.check_text("locker 1234567")


# Test 5: items ordering and filtering
def test_items_ordering_and_filtering() -> None:
    """Test that items returns rows ordered by pinned, updated, id."""
    s = store()
    row(s, "a", scope="owner", status="active", pinned=0, t="2026-12-10T08:00:00+00:00")
    row(s, "b", scope="owner", status="active", pinned=1, t="2026-12-10T08:01:00+00:00")
    row(s, "c", scope="owner", status="active", pinned=0, t="2026-12-10T08:02:00+00:00")
    items = s.items()
    assert [i["id"] for i in items] == ["b", "c", "a"]
    # Same updated, ordered by id
    s.conn.execute(
        "INSERT INTO memories "
        "(id, scope, principal, kind, text, source, status, pinned, created, updated) "
        "VALUES (?, ?, 'me', 'fact', ?, 'owner_said', ?, ?, ?, ?)",
        (
            "d",
            "owner",
            "same updated",
            "active",
            0,
            "2026-12-10T08:03:00+00:00",
            "2026-12-10T08:03:00+00:00",
        ),
    )
    s.conn.execute(
        "INSERT INTO memories "
        "(id, scope, principal, kind, text, source, status, pinned, created, updated) "
        "VALUES (?, ?, 'me', 'fact', ?, 'owner_said', ?, ?, ?, ?)",
        (
            "e",
            "owner",
            "same updated",
            "active",
            0,
            "2026-12-10T08:03:00+00:00",
            "2026-12-10T08:03:00+00:00",
        ),
    )
    items2 = s.items()
    ids = [i["id"] for i in items2]
    assert ids.index("d") < ids.index("e")
    # Filter by status
    s.conn.execute(
        "INSERT INTO memories "
        "(id, scope, principal, kind, text, source, status, pinned, created, updated) "
        "VALUES (?, ?, 'me', 'fact', ?, 'owner_said', ?, ?, ?, ?)",
        (
            "f",
            "owner",
            "proposed",
            "proposed",
            0,
            "2026-12-10T08:04:00+00:00",
            "2026-12-10T08:04:00+00:00",
        ),
    )
    proposed = s.items(status="proposed")
    assert all(i["status"] == "proposed" for i in proposed)
    # Filter by scope
    s.conn.execute(
        "INSERT INTO memories "
        "(id, scope, principal, kind, text, source, status, pinned, created, updated) "
        "VALUES (?, ?, 'me', 'fact', ?, 'owner_said', ?, ?, ?, ?)",
        (
            "g",
            "lead",
            "lead item",
            "active",
            0,
            "2026-12-10T08:05:00+00:00",
            "2026-12-10T08:05:00+00:00",
        ),
    )
    lead = s.items(scope="lead")
    assert all(i["scope"] == "lead" for i in lead)


# Test 6: Hypothesis test
@given(st.text(max_size=400))
def test_check_text_hypothesis(text: str) -> None:
    """Hypothesis: check_text either raises or returns stripped text 1-300 chars.

    Text that looks like a code or account number (``000000``) is refused as a secret.
    """
    stripped = text.strip()
    if not stripped or len(stripped) > 300:
        with pytest.raises(MemoryError):
            MemoryStore.check_text(text)
        return
    try:
        result = MemoryStore.check_text(text)
    except MemoryError as exc:
        assert str(exc) in (SECRET_REASON, STANDING_ORDER_REASON, RESTRICTED_REASON)
    else:
        assert result == stripped
        assert 1 <= len(result) <= 300
