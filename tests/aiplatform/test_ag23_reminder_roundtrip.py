"""Test reminder round-trip operations on the fake bridge (spec 20.16)."""

import json
from dataclasses import replace

import pytest

from aiplatform.personal.bridge import BridgeError, Reminder
from aiplatform.personal.mock_bridge import MockBridge

PLATFORM_LIST = "Platform - Home"
OWNER_LIST = "Personal"


def _make_reminder(
    id_: str, title: str, due: str | None = None, completed: bool = False, notes: str = ""
) -> dict:
    """Build a fixture reminder dict."""
    return {
        "id": id_,
        "list": PLATFORM_LIST,
        "title": title,
        "due": due,
        "completed": completed,
        "notes": notes,
    }


FIXTURE = {
    "calendars": [],
    "events": [],
    "reminder_lists": [PLATFORM_LIST],
    "reminders": [
        _make_reminder("r1", "Buy groceries", "2026-12-15", False, "organic only"),
        _make_reminder("r2", "Pay electric bill", "2026-12-20", False, ""),
        {
            "id": "o1",
            "list": OWNER_LIST,
            "title": "Personal note",
            "due": None,
            "completed": False,
            "notes": "",
        },
    ],
    "contacts": [],
    "mail": [],
    "drafts": [],
}


@pytest.fixture
def bridge() -> MockBridge:
    """A bridge on a fresh copy of the synthetic fixture."""
    return MockBridge(json.loads(json.dumps(FIXTURE)))


def test_create_reminder_roundtrip(bridge: MockBridge) -> None:
    """Snapshot, create, verify id and fields, delete, and compare to snapshot."""
    # Save a complete snapshot of the list before any changes.
    before = bridge.list_reminders(PLATFORM_LIST)
    assert len(before) == 2
    snapshot = list(before)

    # Create a new reminder with empty id.
    new = bridge.upsert_reminder(
        Reminder(
            id="",
            list=PLATFORM_LIST,
            title="New task",
            due="2026-12-25",
            completed=False,
            notes="urgent",
        )
    )
    # Verify the returned id is real (non-empty, follows r-N pattern).
    assert new.id.startswith("r-")
    assert len(new.id) > 2

    # Verify the listing includes the exact fields of the created reminder.
    after_create = bridge.list_reminders(PLATFORM_LIST)
    assert len(after_create) == 3
    assert new in after_create
    assert new.title == "New task"
    assert new.due == "2026-12-25"
    assert new.completed is False
    assert new.notes == "urgent"

    # Delete exactly the created reminder.
    bridge.delete_reminder(new.id)

    # Compare the entire list to the snapshot taken before.
    after_delete = bridge.list_reminders(PLATFORM_LIST)
    assert len(after_delete) == 2
    for orig, current in zip(snapshot, after_delete, strict=False):
        assert orig.id == current.id
        assert orig.title == current.title
        assert orig.due == current.due
        assert orig.completed == current.completed
        assert orig.notes == current.notes


def test_edit_and_restore_reminder(bridge: MockBridge) -> None:
    """Edit then restore one reminder; the untouched sibling survives both writes."""
    # Edit the target (r2) with date, completion, notes and title changes.
    edited = replace(
        Reminder(
            id="r2",
            list=PLATFORM_LIST,
            title="Pay electric bill",
            due="2026-12-20",
            completed=False,
            notes="",
        ),
        title="Pay utility bill",
        due="2026-12-18",
        completed=True,
        notes="auto-pay",
    )
    bridge.upsert_reminder(edited)

    # Read the intermediate list and prove the untouched sibling survives.
    intermediate = bridge.list_reminders(PLATFORM_LIST)
    assert len(intermediate) == 2
    sibling_entry = next(r for r in intermediate if r.id == "r1")
    assert sibling_entry.title == "Buy groceries"
    assert sibling_entry.notes == "organic only"
    assert sibling_entry.due == "2026-12-15"
    assert sibling_entry.completed is False

    # Restore the original target.
    restored = replace(
        edited,
        title="Pay electric bill",
        due="2026-12-20",
        completed=False,
        notes="",
    )
    bridge.upsert_reminder(restored)

    # The sibling still survives the second write.
    final = bridge.list_reminders(PLATFORM_LIST)
    assert len(final) == 2
    sibling_final = next(r for r in final if r.id == "r1")
    assert sibling_final.title == "Buy groceries"
    assert sibling_final.notes == "organic only"

    # And the restored reminder is back to its original state.
    restored_entry = next(r for r in final if r.id == "r2")
    assert restored_entry.title == "Pay electric bill"
    assert restored_entry.due == "2026-12-20"
    assert restored_entry.completed is False
    assert restored_entry.notes == ""


def test_owner_reminder_cannot_move_to_platform_list(bridge: MockBridge) -> None:
    """An existing item from an ordinary list cannot be moved to the platform list by upsert."""
    # Try to upsert an existing owner-list reminder into the platform list (should refuse).
    with pytest.raises(BridgeError):
        bridge.upsert_reminder(Reminder(id="o1", list=PLATFORM_LIST, title="Personal note"))

    # Compare both lists after the refusal: neither should have changed.
    platform_list = bridge.list_reminders(PLATFORM_LIST)
    owner_list = bridge.list_reminders(OWNER_LIST)
    assert len(platform_list) == 2  # original two reminders only
    assert len(owner_list) == 1  # only the owner reminder
    assert platform_list[0].list == PLATFORM_LIST
    assert owner_list[0].list == OWNER_LIST
