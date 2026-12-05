---
id: c2a-mock-bridge
kind: boilerplate
allowed_paths:
  - src/aiplatform/personal/mock_bridge.py
  - tests/aiplatform/test_personal_mock_bridge.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_mock_bridge.py
  - ruff check src/aiplatform/personal/mock_bridge.py tests/aiplatform/test_personal_mock_bridge.py
  - ruff format --check src/aiplatform/personal/mock_bridge.py tests/aiplatform/test_personal_mock_bridge.py
  - mypy src/aiplatform/personal/mock_bridge.py
  - pydoclint src/aiplatform/personal/mock_bridge.py
---
# Build the mock Mac bridge on recorded fixtures

## Goal
Phase 9 runs against a mock of the Mac bridge until the Owner grants the macOS permissions
(spec 24.5). `src/aiplatform/personal/bridge.py` defines the `MacBridge` protocol, its data
classes, `BridgeError`, `PLATFORM_LIST_PREFIX` and the fixture JSON format. Implement
`MockBridge` to that protocol.

## How to work
- Read only `cat src/aiplatform/personal/bridge.py`. Do not read other source files.
- Write the module first, then the tests in two parts, running pytest after each part.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix` on both files.

## Do
Create `src/aiplatform/personal/mock_bridge.py` (module docstring naming spec 20.16 and 24.5)
with `class MockBridge` that implements every method of `MacBridge` with the same signatures:

1. `__init__(self, fixture: dict[str, Any])`: copies the fixture's lists into instance state,
   turning each object into the matching data class (`Calendar`, `Event`, `Reminder`,
   `Contact`, `MailMessage`, `Draft`; JSON lists become tuples). Missing keys mean empty lists.
   Also `self.calls: list[str] = []`. Add `@classmethod from_file(cls, path: Path)` that reads
   the JSON file.
2. Every public method first appends its operation name from `OPERATIONS` to `self.calls`
   (for example `"calendar.create_event"`).
3. `list_events(start, end)`: events with `event.start < end and event.end > start` (string
   comparison is correct for this format), sorted by start.
4. `create_event`: `BridgeError` when the calendar does not exist or is not writable; otherwise
   adds an `Event` with id `f"ev-{n}"` (n counts created events from 1), no attendees, and
   returns it.
5. `move_event` / `delete_event`: `BridgeError` for an unknown id or an event with attendees;
   move replaces the event with new start and end (`dataclasses.replace`).
6. `list_reminders(list_name)`: reminders in that list, in fixture order.
7. `upsert_reminder` / `delete_reminder`: `BridgeError` unless the list (of the reminder given,
   or of the stored reminder for delete) starts with `PLATFORM_LIST_PREFIX`; unknown id on
   delete or on an update is a `BridgeError`. Upsert with an empty `id` adds a copy with id
   `f"r-{n}"` and adds its list to the reminder lists when new; with an id it replaces the
   stored reminder. Returns the stored reminder.
8. `list_contacts`: all contacts.
9. `list_new_mail(since)`: messages with `received >= since`, sorted by received.
10. `create_draft`: adds a `Draft` with id `f"d-{n}"` to `self.drafts` and returns it.
11. There is no send method of any kind.

Tests in `tests/aiplatform/test_personal_mock_bridge.py` (one-line module docstring naming
spec 20.16, plain functions, one-line docstring each) with a `FIXTURE` dict holding two
calendars (`cal-home` writable, `cal-work` not writable), three events (one on 2026-12-08 09-10,
one on 2026-12-09 with attendee `"a@example.org"`, one on 2026-12-10), the list
`"Platform - Me"` with one reminder and the list `"Groceries"` with one reminder, one contact,
and two mail messages received 2026-12-03T08:00:00 and 2026-12-04T08:00:00. Cover: `from_file`
via `tmp_path` gives the same calendars; list_events window picks only the middle day; create on
`cal-work` and on a missing calendar raise; create on `cal-home` then delete works and
`list_events` no longer shows it; move and delete of the attendee event raise; upsert of a new
reminder in "Platform - Me" gets id `r-1` and appears in `list_reminders`; upsert or delete in
"Groceries" raises; list_new_mail since 2026-12-04T00:00:00 returns one message; create_draft
lands in `bridge.drafts`; `calls` records each operation in order; and
`not any(hasattr(MockBridge, n) for n in ("send", "send_mail", "send_draft", "send_message"))`.

## Do not
Change any other file, including `bridge.py`. No third-party imports.

## Done when
Every command under `checks` passes.
