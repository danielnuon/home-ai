---
id: c2b-reminder-mirror
kind: boilerplate
allowed_paths:
  - src/aiplatform/personal/mirror.py
  - tests/aiplatform/test_personal_mirror.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_mirror.py
  - ruff check src/aiplatform/personal/mirror.py tests/aiplatform/test_personal_mirror.py
  - ruff format --check src/aiplatform/personal/mirror.py tests/aiplatform/test_personal_mirror.py
  - mypy src/aiplatform/personal/mirror.py
  - pydoclint src/aiplatform/personal/mirror.py
---
# Plan the Reminders mirror of cases and obligations

## Goal
Cases and obligations with due dates are mirrored into a "Platform - <name>" Reminders list per
principal, so they reach the Owner's iPhone; completing one there closes the case (spec 20.16).
Write the pure planning step: given what should be mirrored and what the lists hold now, say what
to create, update and delete, and which items the Owner completed. No I/O.

## How to work
- Read only `sed -n 1,60p src/aiplatform/personal/bridge.py` and
  `grep -n "class Reminder" -A12 src/aiplatform/personal/bridge.py`. Do not read other files.
- Write the module first, then the tests, running pytest after each.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix` on both files, and
  read what is left with `ruff check --output-format concise`.

## Do
Create `src/aiplatform/personal/mirror.py` (module docstring naming spec 20.16) with:

1. `KEY_PREFIX = "platform-key: "`: a reminder belongs to the platform when one line of its
   `notes` starts with this; the rest of that line is its key (for example `case:abc123`).
2. `def list_name(display_name: str) -> str`: `PLATFORM_LIST_PREFIX + display_name`.
3. `def key_of(reminder: Reminder) -> str | None`: the key from the notes (the rest of the
   line, stripped of spaces), or None.
4. `@dataclass(frozen=True) class Wanted`: `key: str`, `list: str`, `title: str`, `due: str | None`.
5. `@dataclass(frozen=True) class Plan`: `upserts: tuple[Reminder, ...]`,
   `deletes: tuple[str, ...]` (reminder ids), `completed: tuple[str, ...]` (keys).
6. `def plan(wanted: list[Wanted], existing: list[Reminder]) -> Plan`, with these rules:
   - Reminders whose list does not start with `PLATFORM_LIST_PREFIX`, or with no key, are
     ignored entirely (the Owner's own reminders are never touched).
   - A wanted key with no existing reminder: an upsert with `id=""`, the wanted list, title and
     due, `completed=False`, and `notes=KEY_PREFIX + key`.
   - A wanted key whose reminder is completed: its key goes in `completed`; no upsert.
   - A wanted key whose reminder is open but differs in list, title or due: an upsert with the
     existing id and notes and the wanted list, title and due.
   - An open platform reminder whose key is not wanted: its id goes in `deletes`.
   - A completed platform reminder whose key is not wanted: left alone.
   - If two existing reminders carry the same key, keep the first and delete the other's id.
   - If `wanted` holds the same key twice, only the first counts.
   - Output order follows the input order of `wanted`, then of `existing`.

   Write `plan` as small steps so it stays simple (the repo's lint refuses a function with more
   than 10 branches), for example:
   - `_platform(existing) -> tuple[dict[str, Reminder], list[str]]`: keep only reminders in a
     platform list with a key; the first per key goes in the dict, the ids of later duplicates
     in the list (these are always deleted).
   - `_for_wanted(item, current) -> tuple[Reminder | None, str | None]`: the upsert (or None)
     and the completed key (or None) for one wanted item, given its current reminder or None.
   - `plan` loops over the deduplicated `wanted`, then deletes the open platform reminders whose
     key is not wanted, then appends the duplicate ids.

Required test cases besides one per rule: a keyed reminder in the Owner's list "Groceries" with
a wanted key is ignored, so the plan creates a new platform reminder (`id=""`) and never names
the Groceries id; two open platform reminders with one key that is wanted give one possible
update for the first and the second's id in `deletes`; two with a key that is not wanted put
both ids in `deletes`.

Tests in `tests/aiplatform/test_personal_mirror.py` (one-line module docstring naming spec 20.16,
plain functions, one-line docstring each), one per rule above, plus: `key_of` finds the key on
any line of a multi-line note; `plan([], [])` is empty; a full round (one new, one unchanged,
one changed due, one completed, one stale) gives exactly the expected `Plan`.

## Do not
Change any other file. No third-party imports. No I/O.

## Done when
Every command under `checks` passes.
