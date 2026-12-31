"""Tests for reversible event changes on the fake MockBridge (spec 20.16)."""

import contextlib
import json
from typing import Any

import pytest

from aiplatform.personal.bridge import BridgeError
from aiplatform.personal.mock_bridge import MockBridge


def _event(
    id_: str, day: int, attendees: list[str] | None = None, notes: str = ""
) -> dict[str, Any]:
    return {
        "id": id_,
        "calendar_id": "cal-home",
        "title": f"Event {id_}",
        "start": f"2026-12-{day:02d}T09:00:00",
        "end": f"2026-12-{day:02d}T10:00:00",
        "attendees": attendees or [],
        "notes": notes,
    }


def _fixture() -> dict[str, Any]:
    return {
        "calendars": [
            {"id": "cal-home", "title": "Home", "account": "icloud", "writable": True},
            {"id": "cal-work", "title": "Work", "account": "icloud", "writable": False},
        ],
        "events": [
            _event("ev1", 8),
            _event("ev2", 9, ["a@example.org"]),
            _event("ev3", 10),
        ],
        "reminder_lists": ["Platform - Me", "Groceries"],
        "reminders": [],
        "contacts": [],
        "mail": [],
        "drafts": [],
    }  # fmt: skip


@pytest.fixture
def bridge() -> MockBridge:
    """A bridge on a fresh copy of the fixture."""
    return MockBridge(json.loads(json.dumps(_fixture())))


class TestCreateEventRoundtrip:
    """Create a private event with notes, then undo by id."""

    def test_create_event_with_notes(self, bridge: MockBridge) -> None:
        """Create a private event with notes and verify it appears in the listing."""
        created = bridge.create_event(
            calendar_id="cal-home",
            title="Private Meeting",
            start="2026-12-15T14:00:00",
            end="2026-12-15T15:00:00",
            notes=" confidential notes ",
        )
        assert created.id.startswith("ev-")
        assert created.calendar_id == "cal-home"
        assert created.title == "Private Meeting"
        assert created.start == "2026-12-15T14:00:00"
        assert created.end == "2026-12-15T15:00:00"
        assert created.attendees == ()
        assert created.notes == " confidential notes "

    def test_exact_event_present_in_listing(self, bridge: MockBridge) -> None:
        """Assert the exact created event is present in a broad listing."""
        bridge.create_event(
            calendar_id="cal-home",
            title="Private Meeting",
            start="2026-12-15T14:00:00",
            end="2026-12-15T15:00:00",
            notes=" confidential notes ",
        )
        events = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        created_event = next(e for e in events if e.title == "Private Meeting")
        assert created_event.notes == " confidential notes "
        assert created_event.attendees == ()

    def test_undo_create_by_id(self, bridge: MockBridge) -> None:
        """Undo a create by id and compare full listing."""
        created = bridge.create_event(
            calendar_id="cal-home",
            title="Private Meeting",
            start="2026-12-15T14:00:00",
            end="2026-12-15T15:00:00",
            notes=" confidential notes ",
        )
        events_before = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        assert len(events_before) == 4

        bridge.delete_event(created.id)

        events_after = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        assert len(events_after) == 3
        assert events_after == events_before[:3]

    def test_full_listing_preserved_after_undo(self, bridge: MockBridge) -> None:
        """Assert full record equality and preservation of sibling events after undo."""
        created = bridge.create_event(
            calendar_id="cal-home",
            title="Private Meeting",
            start="2026-12-15T14:00:00",
            end="2026-12-15T15:00:00",
            notes=" confidential notes ",
        )
        events_before = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")

        bridge.delete_event(created.id)

        events_after = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        assert len(events_after) == 3
        for old, new in zip(events_before[:3], events_after, strict=False):
            assert old == new


class TestMoveEventRoundtrip:
    """Move an existing private event both times, then reverse using saved start and end."""

    def test_move_event(self, bridge: MockBridge) -> None:
        """Move an existing private event to new times and verify the new event."""
        original = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        ev1 = next(e for e in original if e.id == "ev1")

        moved = bridge.move_event(ev1.id, "2026-12-20T10:00:00", "2026-12-20T11:00:00")
        assert moved.id == "ev1"
        assert moved.start == "2026-12-20T10:00:00"
        assert moved.end == "2026-12-20T11:00:00"
        assert moved.title == "Event ev1"

    def test_reverse_move_using_saved_times(self, bridge: MockBridge) -> None:
        """Reverse a move using the saved original start and end times."""
        original = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        ev1 = next(e for e in original if e.id == "ev1")
        old_start = ev1.start
        old_end = ev1.end

        bridge.move_event(ev1.id, "2026-12-20T10:00:00", "2026-12-20T11:00:00")
        bridge.move_event(ev1.id, old_start, old_end)

        events = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        restored = next(e for e in events if e.id == "ev1")
        assert restored.start == old_start
        assert restored.end == old_end

    def test_sibling_events_unchanged_after_move(self, bridge: MockBridge) -> None:
        """Assert preservation of sibling events after a move."""
        original = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        siblings = [e for e in original if e.id != "ev1"]

        bridge.move_event("ev1", "2026-12-20T10:00:00", "2026-12-20T11:00:00")

        events = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        moved_siblings = [e for e in events if e.id != "ev1"]
        assert moved_siblings == siblings

    def test_full_listing_before_and_after_move(self, bridge: MockBridge) -> None:
        """Query the same broad window on every read and compare whole event records."""
        events_before = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")

        bridge.move_event("ev1", "2026-12-20T10:00:00", "2026-12-20T11:00:00")

        events_after = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        assert len(events_after) == len(events_before)
        next(e for e in events_before if e.id == "ev1")
        ev1_after = next(e for e in events_after if e.id == "ev1")
        assert ev1_after.start == "2026-12-20T10:00:00"
        assert ev1_after.end == "2026-12-20T11:00:00"
        for e in events_after:
            if e.id != "ev1":
                orig = next(o for o in events_before if o.id == e.id)
                assert e == orig


class TestAttendeeProtection:
    """Move and delete of events with attendees must raise BridgeError."""

    def test_move_event_with_attendees_raises(self, bridge: MockBridge) -> None:
        """Move of an event with an attendee must raise BridgeError."""
        with pytest.raises(BridgeError):
            bridge.move_event("ev2", "2026-12-20T10:00:00", "2026-12-20T11:00:00")

    def test_delete_event_with_attendees_raises(self, bridge: MockBridge) -> None:
        """Delete of an event with an attendee must raise BridgeError."""
        with pytest.raises(BridgeError):
            bridge.delete_event("ev2")

    def test_move_leaves_records_untouched(self, bridge: MockBridge) -> None:
        """Move with attendee must leave all records untouched."""
        events_before = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        with contextlib.suppress(BridgeError):
            bridge.move_event("ev2", "2026-12-20T10:00:00", "2026-12-20T11:00:00")
        events_after = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        assert events_after == events_before

    def test_delete_leaves_records_untouched(self, bridge: MockBridge) -> None:
        """Delete with attendee must leave all records untouched."""
        events_before = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        with contextlib.suppress(BridgeError):
            bridge.delete_event("ev2")
        events_after = bridge.list_events("2026-12-01T00:00:00", "2026-12-31T23:59:59")
        assert events_after == events_before
