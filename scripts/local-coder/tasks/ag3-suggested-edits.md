---
id: ag3-suggested-edits
kind: feature
risk: R2
priority: 70
steps: 90
minutes: 60
data_class: public
depends_on: [ag2-suggested-text]
gates: [done:fc1c-filing-edits, done:uc1-change-records]
allowed_paths:
  - src/aiplatform/aivault/suggested_edits.py
  - tests/aiplatform/test_ag3_suggested_edits.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag3_suggested_edits.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/suggested_edits.py tests/aiplatform/test_ag3_suggested_edits.py
  - ruff format --check src/aiplatform/aivault/suggested_edits.py tests/aiplatform/test_ag3_suggested_edits.py
  - mypy --follow-imports=silent src/aiplatform/aivault/suggested_edits.py
  - pydoclint src/aiplatform/aivault/suggested_edits.py
---
# Suggestions: build the exact change

## Goal
Write the bodies this file marks with `_not_written("ag3-suggested-edits")`, exactly as their docstrings say. It is `build` in src/aiplatform/aivault/suggested_edits.py. Leave `shown` alone. Use one private function per kind and one for the titles, so no function gets long. `check_values` and `changed_text` are written; call them, don't copy them. Import `filing`, `layout`, `migrate`, `notes` and `changes` as modules.

## Tests
Create tests/aiplatform/test_ag3_suggested_edits.py. Make the vault folders as the `vault` fixture of tests/aiplatform/test_aivault_service.py does. `now` is 2026-12-23 14:00 UTC.
- `note.edit` with `due` 2027-01-09: one edit whose `before` is the file's text, the title `Move “Roof” to January 9, 2027`; with `due` 2026-12-30 `Move “Roof” to December 30`, and `did` starts with `Moved`. One value of each other kind gives its row of `TITLES`; two values give `Update “Roof”`.
- `note.done`: `status: done` and nothing else changed. A done note and one with `repeat` are refused with their sentences.
- `note.file` on a capture: the two edits of `filing.filing_edits`. On a project note it is refused.
- `note.create` from an internal project: a new note in `notes/` (a project in `projects/`), `before` None, which `parse_note` reads back with every value, and `digest` is the source note's. The class of the edit's path is the source's.
- `notes/atlas-watch.md` and `notes/Atlas-Watch.md` are refused for every kind but `note.create`'s own new path, and as a source too. So are `drafts/x.md` and `captures/x.md` for an edit, `../x.md`, and `notes/x.txt`.
- An edit that sets what is already there: "That changes nothing.".
- A missing note, a link and a note that isn't UTF-8: "That note can't be read.".
- A title of 100 characters is cut to 80 with `…` at the end.
- Nothing on disk changes in any test (compare every file before and after).

## Read only these
- `sed -n 1,95p src/aiplatform/aivault/suggested_edits.py`
- `sed -n '/^def build/,/^def shown/p' src/aiplatform/aivault/suggested_edits.py`
- `sed -n '/^def filing_edits/,/^    Returns:/p' src/aiplatform/aivault/filing.py`
- `sed -n '/^def read_note/,/^def save/p' src/aiplatform/aivault/changes.py`
- `sed -n '/^def slug/,/^    # Convert/p' src/aiplatform/vault/migrate.py`
- `sed -n 18,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
