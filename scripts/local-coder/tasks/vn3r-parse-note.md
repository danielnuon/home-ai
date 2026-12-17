---
id: vn3r-parse-note
kind: feature
priority: 22
steps: 120
minutes: 50
data_class: public
depends_on: [vn2r-checklist, vn1t-front-matter-tests]
replaces: [vn3-parse-note]
allowed_paths:
  - src/aiplatform/vault/notes.py
  - tests/aiplatform/test_vault_parse_note.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_parse_note.py
  - ruff check src/aiplatform/vault/notes.py tests/aiplatform/test_vault_parse_note.py
  - ruff format --check src/aiplatform/vault/notes.py tests/aiplatform/test_vault_parse_note.py
  - python -m pytest -q tests/aiplatform/test_vault_front_matter.py tests/aiplatform/test_vault_checklist.py tests/aiplatform/test_vault_interfaces.py
---
# Vault notes: write `parse_note`

## Goal
Spec v2 §7.2: turn a note's text into a `Note`. Write the body of `parse_note` in
`src/aiplatform/vault/notes.py`, delete the `_not_written` helper, and write tests.

## How to work
- Read lines 1-70 of `src/aiplatform/vault/notes.py` (imports, constants, `Note`, `Task`).
  Then `grep -n "def parse_note\|def _not_written\|NoReturn" src/aiplatform/vault/notes.py`
  and read only from `def parse_note` to the end of the file. Do not read the bodies of
  `split_front_matter` or `checklist`; call them: `values, body, first = split_front_matter(text)`
  and `checklist(body, first)`.
- Replace ONLY the two lines `_ = (text, rel, cls)` and `_not_written("vn3-parse-note")`.
  Remove the `# noqa: DOC502 ...` comment on this function's closing docstring line.
  Do not change any docstring or constant (`tests/aiplatform/test_vault_interfaces.py` pins
  them).
- Then delete the whole `_not_written` function and the `NoReturn` import (nothing else
  uses them after this task).
- Put each value check in small private helpers (for example `_choice`, `_slug`, `_int_in`,
  `_date`, `_datetime`) so `parse_note` stays under complexity 10. Each helper raises
  `NoteError` naming the key, e.g. `NoteError("due: not a date")`. Never put the value
  itself in the message.
- Length check first: `len(text.encode()) > MAX_NOTE_BYTES` raises before parsing.
- `updated`: accept `YYYY-MM-DDTHH:MM` and `YYYY-MM-DDTHH:MM:SS` only; refuse a time zone
  suffix or a date alone. `due`: `date.fromisoformat` on exactly `YYYY-MM-DD` (check with a
  regex first; `fromisoformat` alone accepts other forms).
- `lead_days` and `priority`: digits only (regex `[0-9]+`), so `"+1"`, `"1.0"`, `" 1"`
  are refused.
- Slug regex for `area` and `asset`: `[a-z0-9][a-z0-9-]{0,63}` with `fullmatch`.
- Title: first body line starting with `"# "`, text after it stripped; if that is empty or
  there is none, the last part of `rel` with a trailing `.md` removed.

## Tests (new file `tests/aiplatform/test_vault_parse_note.py`, about 12 tests)
Use `from aiplatform.tool_server.identity import DataClass` and
`from aiplatform.vault.notes import Note, NoteError, Task, parse_note`.
1. A full project note (all ten keys valid, a `# Roof` heading, one task) gives the exact
   `Note(...)` with `due=date(2026, 12, 20)`, `updated=datetime(2026, 12, 17, 10, 0)`,
   `lead_days=14`, `priority=1`, `cls=DataClass.INTERNAL`, `rel="projects/roof.md"`.
2. No front matter: type "note", title from the file name, all optional fields None.
3. Title falls back to the file name when the heading is `"# "` only.
4. Each bad value raises NoteError (parametrize): type "bogus", status "open", due
   "2026-13-01", due "2026-12-1", due "20261220", updated "2026-12-17", updated
   "2026-12-17T10:00+00:00", lead_days "-1", lead_days "367", lead_days "+1", priority
   "4", priority "0", area "Home", area "-x", asset "a b".
5. lead_days "0" and "366" are kept; priority "3" is kept.
6. `updated: 2026-12-17T10:00:05` keeps the seconds.
7. Text over `MAX_NOTE_BYTES` raises.
8. The error message never contains the bad value (use a value like "SECRETVALUE" for
   `area`, check `"SECRETVALUE" not in str(err)`).
9. Hypothesis `@given(st.text(max_size=300))` on `"---\n" + s + "\n---\n"`: returns a Note
   or raises NoteError, nothing else.

