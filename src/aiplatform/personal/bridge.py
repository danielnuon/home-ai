"""The Mac bridge's fixed operation list, as the platform sees it (spec 20.16, C17).

The real bridge is a small Swift helper running as the Owner's LaunchAgent (EventKit, Contacts
and Mail scripting) and is built later in Phase 9; until the Owner grants the macOS permissions
(OI-15) the platform runs against `MockBridge` (`mock_bridge.py`) on recorded fixtures (24.5).
Both implement `MacBridge`, so nothing above this module knows which one it has.

The operation list is fixed and small on purpose (risk class R3): read calendars, create, move
and delete the Owner's own events without attendees, read and write reminders in the
platform's own lists, read contacts, list new mail and create drafts. There is no send
operation: `mail.send` is off until Phase 16, and "no send is possible by any path" is a
Phase 9 exit criterion.

Mail bodies leave the bridge only as `MailMessage.body`, which callers must hand to a reader
context (20.7 rule 2) and never to an agent.

Fixture format (one JSON file per bridge, read by `MockBridge`)::

    {
      "calendars": [{"id": "cal-home", "title": "Home", "account": "icloud", "writable": true}],
      "events": [{"id": "ev1", "calendar_id": "cal-home", "title": "Dentist",
                  "start": "2026-12-08T09:00:00", "end": "2026-12-08T10:00:00",
                  "attendees": [], "notes": ""}],
      "reminder_lists": ["Platform - Me"],
      "reminders": [{"id": "r1", "list": "Platform - Me", "title": "Renew passport",
                     "due": "2026-12-20", "completed": false, "notes": ""}],
      "contacts": [{"id": "c1", "name": "Dr. Lee", "emails": ["lee@example.org"],
                    "phones": []}],
      "mail": [{"id": "m1", "account": "icloud", "mailbox": "INBOX",
                "sender": "billing@example.com", "subject": "Your bill",
                "received": "2026-12-04T08:00:00", "body": "..."}],
      "drafts": []
    }

Times are local wall-clock ISO 8601 without an offset, as EventKit reports them in the Mac's
time zone; dates are ``YYYY-MM-DD``.
"""

from dataclasses import dataclass, field
from typing import Protocol

OPERATIONS = (
    "calendar.list_calendars",
    "calendar.list_events",
    "calendar.create_event",
    "calendar.move_event",
    "calendar.delete_event",
    "reminders.list",
    "reminders.upsert",
    "reminders.delete",
    "contacts.list",
    "mail.list_new",
    "mail.create_draft",
)
"""The bridge's whole operation list (20.16). Anything else is refused by the real bridge."""

PLATFORM_LIST_PREFIX = "Platform - "
"""Reminder lists the platform owns: one per principal, named by display name (20.16)."""


class BridgeError(RuntimeError):
    """The bridge refused or failed an operation; the message says which and why."""


@dataclass(frozen=True)
class Calendar:
    """One calendar configured on the Mac."""

    id: str
    title: str
    account: str
    writable: bool


@dataclass(frozen=True)
class Event:
    """One calendar event; ``attendees`` is empty for the Owner's own events."""

    id: str
    calendar_id: str
    title: str
    start: str
    end: str
    attendees: tuple[str, ...] = ()
    notes: str = ""


@dataclass(frozen=True)
class Reminder:
    """One reminder; ``due`` is a date or None."""

    id: str
    list: str
    title: str
    due: str | None = None
    completed: bool = False
    notes: str = ""


@dataclass(frozen=True)
class Contact:
    """One contact card."""

    id: str
    name: str
    emails: tuple[str, ...] = ()
    phones: tuple[str, ...] = ()


@dataclass(frozen=True)
class MailMessage:
    """One received message; ``body`` goes to a reader context only (20.7 rule 2)."""

    id: str
    account: str
    mailbox: str
    sender: str
    subject: str
    received: str
    body: str = field(repr=False, default="")


@dataclass(frozen=True)
class Draft:
    """A draft the bridge created in the account's Drafts folder."""

    id: str
    account: str
    to: tuple[str, ...]
    subject: str
    body: str = field(repr=False, default="")


class MacBridge(Protocol):
    """What the platform may ask of the Mac's own accounts; the list in `OPERATIONS`."""

    def list_calendars(self) -> list[Calendar]:
        """Every calendar configured on the Mac."""
        ...

    def list_events(self, start: str, end: str) -> list[Event]:
        """Events overlapping ``[start, end)`` on every calendar, ordered by start."""
        ...

    def create_event(self, calendar_id: str, title: str, start: str, end: str,
                     notes: str = "") -> Event:  # fmt: skip
        """Create one of the Owner's own events, with no attendees, on a writable calendar."""
        ...

    def move_event(self, event_id: str, start: str, end: str) -> Event:
        """Move an event that has no attendees to new times."""
        ...

    def delete_event(self, event_id: str) -> None:
        """Delete an event that has no attendees (how undo reverses a create, 20.12)."""
        ...

    def list_reminders(self, list_name: str) -> list[Reminder]:
        """Every reminder in one list, completed ones included."""
        ...

    def upsert_reminder(self, reminder: Reminder) -> Reminder:
        """Create (empty ``id``) or update a reminder in a platform-owned list."""
        ...

    def delete_reminder(self, reminder_id: str) -> None:
        """Delete a reminder from a platform-owned list."""
        ...

    def list_contacts(self) -> list[Contact]:
        """Every contact card."""
        ...

    def list_new_mail(self, since: str) -> list[MailMessage]:
        """Messages received at or after ``since``, oldest first."""
        ...

    def create_draft(self, account: str, to: tuple[str, ...], subject: str,
                     body: str) -> Draft:  # fmt: skip
        """Save a draft in the account's Drafts folder; never sends it."""
        ...
