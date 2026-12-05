"""Mock Mac bridge on recorded fixtures (spec 20.16, 24.5).

Implements the `MacBridge` protocol against a JSON fixture so Phase 9 can run without macOS
permissions. It keeps the real bridge's limits: events with attendees are not moved or deleted,
only platform-owned reminder lists are written, and there is no send operation. New ids come
from per-kind counters, so an id is never reused after a delete.
"""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from aiplatform.personal.bridge import (
    PLATFORM_LIST_PREFIX,
    BridgeError,
    Calendar,
    Contact,
    Draft,
    Event,
    MailMessage,
    Reminder,
)

_TUPLE_FIELDS = ("attendees", "emails", "phones", "to")
"""JSON lists that become tuples, so the frozen data classes stay hashable."""


def _fields(raw: dict[str, Any]) -> dict[str, Any]:
    """A fixture object with its JSON lists turned into tuples."""
    return {k: tuple(v) if k in _TUPLE_FIELDS else v for k, v in raw.items()}


class MockBridge:
    """Mock implementation of `MacBridge` backed by a fixture dict."""

    def __init__(self, fixture: dict[str, Any]) -> None:
        """Copy the fixture's lists into instance state as data classes; missing keys are empty.

        Args:
            fixture: An object in the format of `aiplatform.personal.bridge`'s docstring.
        """
        self.calendars = [Calendar(**_fields(c)) for c in fixture.get("calendars", [])]
        self.events = [Event(**_fields(e)) for e in fixture.get("events", [])]
        self.reminder_lists = list(fixture.get("reminder_lists", []))
        self.reminders = [Reminder(**_fields(r)) for r in fixture.get("reminders", [])]
        self.contacts = [Contact(**_fields(c)) for c in fixture.get("contacts", [])]
        self.mail = [MailMessage(**_fields(m)) for m in fixture.get("mail", [])]
        self.drafts = [Draft(**_fields(d)) for d in fixture.get("drafts", [])]
        self.calls: list[str] = []
        self._created = {"ev": 0, "r": 0, "d": 0}

    @classmethod
    def from_file(cls, path: Path) -> "MockBridge":
        """Load a mock bridge from a JSON fixture file.

        Args:
            path: The fixture file.

        Returns:
            The bridge.
        """
        return cls(json.loads(path.read_text()))

    def _new_id(self, kind: str) -> str:
        self._created[kind] += 1
        return f"{kind}-{self._created[kind]}"

    def list_calendars(self) -> list[Calendar]:
        """Every calendar configured on the Mac."""
        self.calls.append("calendar.list_calendars")
        return list(self.calendars)

    def list_events(self, start: str, end: str) -> list[Event]:
        """Events overlapping ``[start, end)`` on every calendar, ordered by start."""
        self.calls.append("calendar.list_events")
        return sorted((e for e in self.events if e.start < end and e.end > start),
                      key=lambda e: e.start)  # fmt: skip

    def create_event(self, calendar_id: str, title: str, start: str, end: str,
                     notes: str = "") -> Event:  # fmt: skip
        """Create one of the Owner's own events, with no attendees, on a writable calendar."""
        self.calls.append("calendar.create_event")
        calendar = next((c for c in self.calendars if c.id == calendar_id), None)
        if calendar is None:
            raise BridgeError(f"calendar {calendar_id} does not exist")
        if not calendar.writable:
            raise BridgeError(f"calendar {calendar_id} is not writable")
        event = Event(self._new_id("ev"), calendar_id, title, start, end, (), notes)
        self.events.append(event)
        return event

    def _own_event(self, event_id: str, action: str) -> int:
        for i, event in enumerate(self.events):
            if event.id == event_id:
                if event.attendees:
                    raise BridgeError(f"event {event_id} has attendees and cannot be {action}")
                return i
        raise BridgeError(f"event {event_id} not found")

    def move_event(self, event_id: str, start: str, end: str) -> Event:
        """Move an event that has no attendees to new times."""
        self.calls.append("calendar.move_event")
        i = self._own_event(event_id, "moved")
        self.events[i] = replace(self.events[i], start=start, end=end)
        return self.events[i]

    def delete_event(self, event_id: str) -> None:
        """Delete an event that has no attendees."""
        self.calls.append("calendar.delete_event")
        del self.events[self._own_event(event_id, "deleted")]

    def list_reminders(self, list_name: str) -> list[Reminder]:
        """Every reminder in one list, completed ones included."""
        self.calls.append("reminders.list")
        return [r for r in self.reminders if r.list == list_name]

    def _platform_reminder(self, reminder_id: str) -> int:
        for i, stored in enumerate(self.reminders):
            if stored.id == reminder_id:
                if not stored.list.startswith(PLATFORM_LIST_PREFIX):
                    raise BridgeError(f"list {stored.list} is not a platform-owned list")
                return i
        raise BridgeError(f"reminder {reminder_id} not found")

    def upsert_reminder(self, reminder: Reminder) -> Reminder:
        """Create (empty ``id``) or update a reminder in a platform-owned list.

        An update must find the stored reminder in a platform list too, so an Owner's reminder
        can never be moved into one.
        """
        self.calls.append("reminders.upsert")
        if not reminder.list.startswith(PLATFORM_LIST_PREFIX):
            raise BridgeError(f"list {reminder.list} is not a platform-owned list")
        if reminder.id:
            i = self._platform_reminder(reminder.id)
            self.reminders[i] = reminder
            return reminder
        stored = replace(reminder, id=self._new_id("r"))
        self.reminders.append(stored)
        if stored.list not in self.reminder_lists:
            self.reminder_lists.append(stored.list)
        return stored

    def delete_reminder(self, reminder_id: str) -> None:
        """Delete a reminder from a platform-owned list."""
        self.calls.append("reminders.delete")
        del self.reminders[self._platform_reminder(reminder_id)]

    def list_contacts(self) -> list[Contact]:
        """Every contact card."""
        self.calls.append("contacts.list")
        return list(self.contacts)

    def list_new_mail(self, since: str) -> list[MailMessage]:
        """Messages received at or after ``since``, oldest first."""
        self.calls.append("mail.list_new")
        return sorted((m for m in self.mail if m.received >= since), key=lambda m: m.received)

    def create_draft(self, account: str, to: tuple[str, ...], subject: str,
                     body: str) -> Draft:  # fmt: skip
        """Save a draft in the account's Drafts folder; never sends it."""
        self.calls.append("mail.create_draft")
        draft = Draft(self._new_id("d"), account, tuple(to), subject, body)
        self.drafts.append(draft)
        return draft
