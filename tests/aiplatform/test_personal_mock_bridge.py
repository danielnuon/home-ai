"""Tests for MockBridge (spec 20.16)."""

import json
from pathlib import Path
from typing import Any

import pytest

from aiplatform.personal.bridge import BridgeError, Reminder
from aiplatform.personal.mock_bridge import MockBridge


def _event(id_: str, day: int, attendees: list[str] | None = None) -> dict[str, Any]:
    return {
        "id": id_,
        "calendar_id": "cal-home",
        "title": f"Event {id_}",
        "start": f"2026-12-{day:02d}T09:00:00",
        "end": f"2026-12-{day:02d}T10:00:00",
        "attendees": attendees or [],
        "notes": "",
    }


FIXTURE: dict[str, Any] = {
    "calendars": [
        {"id": "cal-home", "title": "Home", "account": "icloud", "writable": True},
        {"id": "cal-work", "title": "Work", "account": "icloud", "writable": False},
    ],
    "events": [_event("ev1", 8), _event("ev2", 9, ["a@example.org"]), _event("ev3", 10)],
    "reminder_lists": ["Platform - Me", "Groceries"],
    "reminders": [
        {"id": "r1", "list": "Platform - Me", "title": "Renew passport", "due": "2026-12-20"},
        {"id": "g1", "list": "Groceries", "title": "Buy milk", "due": None},
    ],
    "contacts": [{"id": "c1", "name": "Dr. Lee", "emails": ["lee@example.org"], "phones": []}],
    "mail": [
        {"id": "m2", "account": "icloud", "mailbox": "INBOX", "sender": "news@example.com",
         "subject": "Newsletter", "received": "2026-12-04T08:00:00", "body": "..."},
        {"id": "m1", "account": "icloud", "mailbox": "INBOX", "sender": "billing@example.com",
         "subject": "Your bill", "received": "2026-12-03T08:00:00", "body": "..."},
    ],
}  # fmt: skip


@pytest.fixture
def bridge() -> MockBridge:
    """A bridge on a fresh copy of the fixture."""
    return MockBridge(json.loads(json.dumps(FIXTURE)))


def test_from_file_gives_same_calendars(tmp_path: Path, bridge: MockBridge) -> None:
    """from_file via tmp_path gives the same calendars."""
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps(FIXTURE))
    assert MockBridge.from_file(path).list_calendars() == bridge.list_calendars()


def test_fixture_lists_become_tuples(bridge: MockBridge) -> None:
    """JSON lists become tuples, so the frozen records hash (review finding on C2a)."""
    event = bridge.list_events("2026-12-09T00:00:00", "2026-12-10T00:00:00")[0]
    assert event.attendees == ("a@example.org",)
    assert hash(event)
    assert bridge.list_contacts()[0].emails == ("lee@example.org",)


def test_list_events_window_picks_only_middle_day(bridge: MockBridge) -> None:
    """list_events window picks only the middle day."""
    result = bridge.list_events("2026-12-09T00:00:00", "2026-12-10T00:00:00")
    assert [e.id for e in result] == ["ev2"]


@pytest.mark.parametrize("calendar_id", ["cal-work", "cal-missing"])
def test_create_needs_a_writable_calendar(bridge: MockBridge, calendar_id: str) -> None:
    """Create on a read-only or missing calendar raises BridgeError."""
    with pytest.raises(BridgeError):
        bridge.create_event(calendar_id, "Test", "2026-12-11T09:00:00", "2026-12-11T10:00:00")


def test_create_then_delete_and_ids_are_never_reused(bridge: MockBridge) -> None:
    """Created events count from ev-1, delete removes them, and a deleted id is not reused."""
    first = bridge.create_event("cal-home", "New", "2026-12-11T09:00:00", "2026-12-11T10:00:00")
    assert first.id == "ev-1"
    assert first.attendees == ()
    bridge.delete_event("ev-1")
    assert bridge.list_events("2026-12-11T00:00:00", "2026-12-12T00:00:00") == []
    second = bridge.create_event("cal-home", "Again", "2026-12-11T09:00:00", "2026-12-11T10:00:00")
    assert second.id == "ev-2"


def test_move_changes_the_times(bridge: MockBridge) -> None:
    """Moving an own event changes its start and end."""
    moved = bridge.move_event("ev3", "2026-12-10T15:00:00", "2026-12-10T16:00:00")
    assert (moved.start, moved.end) == ("2026-12-10T15:00:00", "2026-12-10T16:00:00")


@pytest.mark.parametrize("event_id", ["ev2", "nope"])
def test_move_and_delete_refuse_attendee_and_unknown_events(bridge: MockBridge,
                                                            event_id: str) -> None:  # fmt: skip
    """Move and delete of the attendee event or an unknown id raise BridgeError."""
    with pytest.raises(BridgeError):
        bridge.move_event(event_id, "2026-12-09T16:00:00", "2026-12-09T17:00:00")
    with pytest.raises(BridgeError):
        bridge.delete_event(event_id)


def test_upsert_new_reminder_in_platform_list(bridge: MockBridge) -> None:
    """A new reminder in Platform - Me gets id r-1 and appears in list_reminders."""
    result = bridge.upsert_reminder(Reminder(id="", list="Platform - Me", title="New task"))
    assert result.id == "r-1"
    assert [r.id for r in bridge.list_reminders("Platform - Me")] == ["r1", "r-1"]


def test_new_platform_list_is_recorded(bridge: MockBridge) -> None:
    """A reminder in a new platform list adds that list."""
    bridge.upsert_reminder(Reminder(id="", list="Platform - Mom", title="Call the bank"))
    assert "Platform - Mom" in bridge.reminder_lists


def test_owner_lists_are_never_written(bridge: MockBridge) -> None:
    """Groceries is never written, and an Owner reminder cannot move into a platform list."""
    with pytest.raises(BridgeError):
        bridge.upsert_reminder(Reminder(id="", list="Groceries", title="Buy eggs"))
    with pytest.raises(BridgeError):
        bridge.delete_reminder("g1")
    with pytest.raises(BridgeError):
        bridge.upsert_reminder(Reminder(id="g1", list="Platform - Me", title="Buy milk"))
    assert [r.id for r in bridge.list_reminders("Groceries")] == ["g1"]


def test_list_new_mail_since(bridge: MockBridge) -> None:
    """list_new_mail is inclusive of since and sorted by received."""
    assert [m.id for m in bridge.list_new_mail("2026-12-04T00:00:00")] == ["m2"]
    assert [m.id for m in bridge.list_new_mail("2026-12-03T08:00:00")] == ["m1", "m2"]


def test_create_draft_lands_in_drafts(bridge: MockBridge) -> None:
    """create_draft lands in bridge.drafts."""
    draft = bridge.create_draft("icloud", ("to@example.org",), "Subject", "Body")
    assert draft.id == "d-1"
    assert bridge.drafts == [draft]


def test_calls_records_each_operation_in_order(bridge: MockBridge) -> None:
    """Calls records each operation in order, a refused one included."""
    bridge.list_calendars()
    bridge.create_event("cal-home", "Test", "2026-12-11T09:00:00", "2026-12-11T10:00:00")
    with pytest.raises(BridgeError):
        bridge.delete_event("ev2")
    bridge.list_reminders("Platform - Me")
    bridge.list_contacts()
    bridge.list_new_mail("2026-12-01T00:00:00")
    bridge.create_draft("icloud", (), "Subj", "Body")
    assert bridge.calls == [
        "calendar.list_calendars",
        "calendar.create_event",
        "calendar.delete_event",
        "reminders.list",
        "contacts.list",
        "mail.list_new",
        "mail.create_draft",
    ]


def test_no_send_methods() -> None:
    """No send methods on MockBridge."""
    assert not [n for n in dir(MockBridge) if "send" in n.lower()]
