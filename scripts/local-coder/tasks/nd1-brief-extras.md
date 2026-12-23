---
id: nd1-brief-extras
kind: feature
risk: R2
priority: 8
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/aivault/extras.py
  - tests/aiplatform/test_nd1_brief_extras.py
checks:
  - python -m pytest -q tests/aiplatform/test_nd1_brief_extras.py
  - ruff check src/aiplatform/aivault/extras.py tests/aiplatform/test_nd1_brief_extras.py
  - ruff format --check src/aiplatform/aivault/extras.py tests/aiplatform/test_nd1_brief_extras.py
  - mypy --follow-imports=silent src/aiplatform/aivault/extras.py
  - pydoclint src/aiplatform/aivault/extras.py
---
# Vault service: reminders and warranty dates for the brief

## Goal
After the move to the vault the daily brief loses its "Waiting on you" lines, and the weekly review reads warranty dates from a table that no longer changes. Create the new file src/aiplatform/aivault/extras.py with two pure reads over one class's open index connection. The module docstring says that, and that the service decides who may ask. Other tasks connect them.

Constants, each with a docstring: `NUDGE_AFTER_DAYS = 3`, `NUDGE_UNTIL_DAYS = 14` (from then on the weekly review lists it as stale), `RENEWAL_DAYS = 30`, `EXTRAS_MAX = 50`. Titles are cut to `listings.LISTED_TITLE_MAX` (`from aiplatform.aivault import listings`).

1. `nudges(conn, hidden_areas, today) -> list[dict[str, str]]`: tasks where the next step is the Owner's and nothing has happened for a while. A row of `notes` with `type = 'task'` and `status = 'active'` that either has a `next_action` that is not empty, or has a line `- status: waiting_on_owner` in `body` (a case that came from the old database). It was last touched on the later of the date in `updated` (its first 10 characters, when set) and the UTC date of `mtime`. Keep it when that date is at least `NUDGE_AFTER_DAYS` and less than `NUDGE_UNTIL_DAYS` days before `today`. Each entry: `rel`, `title`, `area` (`""` when missing), `when` (that date as ISO text). Sorted by `when`, then `title`.
2. `renewals(conn, hidden_areas, today) -> list[dict[str, str]]`: rows with `type = 'asset'` whose body has a line `- warranty_end: YYYY-MM-DD` (anything after the date is ignored; the first line with a real date counts) between `today - RENEWAL_DAYS` and `today + RENEWAL_DAYS` days, both included. A status of `done` or `dropped` is left out. Same four keys, `when` is the end date, same order.

Both leave out rows whose `area` is in `hidden_areas` (a missing area stays in), in the SQL with one `?` per area, and return at most `EXTRAS_MAX`, counted after every rule. An `updated` that is not a date counts as missing. Lines are matched with a compiled regular expression with `re.MULTILINE`, never by running anything found in a note.

## Tests
Create tests/aiplatform/test_nd1_brief_extras.py.
Build the index in memory: `Index(sqlite3.connect(":memory:", isolation_level=None))`, `migrate()`, then insert rows into `notes` directly. `today` is a fixed date.
- `nudges`: touched 3 and 13 days ago is in; 2 and 14 days ago is out. An old `updated` with a file time of yesterday is out; an old file time with a recent `updated` is out.
- Status `waiting`, `done` and NULL are out; a project is out; no `next_action` and no old-status line is out; no `next_action` but `- status: waiting_on_owner` in the body is in; that phrase in the middle of a sentence is out.
- `renewals`: 30 days ago, today and in 30 days are in; 31 days either way is out. A task with such a line is out. `- warranty_end: soon` and `- warranty_end: 2026-02-31` are out and raise nothing.
- For both: a hidden area is out, no area is in with `area` `""`; a 5,000-character title comes back with 120; with `EXTRAS_MAX` patched to 2, three matches beside many in a hidden area give the first two in order.
- No body text is in `repr` of either answer.

## Read only these
- `sed -n '/^CREATE TABLE IF NOT EXISTS notes/,/^);/p' src/aiplatform/vault/index.py`
- `sed -n '/^class Index/,/    def upsert/p' src/aiplatform/vault/index.py`
- `sed -n 1,30p src/aiplatform/aivault/listings.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
