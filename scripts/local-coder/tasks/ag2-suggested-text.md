---
id: ag2-suggested-text
kind: feature
risk: R2
priority: 70
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - src/aiplatform/aivault/suggested_edits.py
  - tests/aiplatform/test_ag2_suggested_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag2_suggested_text.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/suggested_edits.py tests/aiplatform/test_ag2_suggested_text.py
  - ruff format --check src/aiplatform/aivault/suggested_edits.py tests/aiplatform/test_ag2_suggested_text.py
  - mypy --follow-imports=silent src/aiplatform/aivault/suggested_edits.py
  - pydoclint src/aiplatform/aivault/suggested_edits.py
---
# Suggestions: check the values and write the new text

## Goal
Write the bodies this file marks with `_not_written("ag2-suggested-text")`, exactly as their docstrings say. They are `check_values` and `changed_text` in src/aiplatform/aivault/suggested_edits.py. Leave the other stubs alone. To write one front matter line use `migrate.front_matter({key: value}).split("\n")[1]`.

## Tests
Create tests/aiplatform/test_ag2_suggested_text.py.
- `check_values`: one good example per kind comes back equal. Refused: a missing required key, an extra key, a list as `values`, a number as a value, a blank value, one with a space at the end, a tab, U+202E and U+2028 in a title, a line break in `next_action`, six lines in `add`, a line `---` in `add`, 201 characters of `next_action`, `status` done, `area` not in `areas`, `due` `2026-02-30`, `20260102` and `2026-1-2`, a `due` with type `note`, `note.edit` with `{}`, `note.done` with a key, the kind `note.delete`.
- `changed_text`: a changed `due` keeps its place and every other line; a new `next_action` comes right before the closing `---`; two new keys keep the order of `front`; `add` alone on a note without front matter adds no block; a value such as `Call: ask # 2` reads back exactly.
- An unknown key with a list under it (`tags:` and `- a`) and a comment line stay byte for byte.
- A body that has its own `due: x` line or a `---` line isn't touched.
- `\r\n` in the note, no closing `---`, a repeated `due`: "That note can't be changed here.".
- A Hypothesis test (`max_examples=100`): for text bodies without `\r` and a `next_action` of letters, spaces, `:` and `#` (stripped, not blank), `parse_note` of the result has that `next_action`, and the old text's body is unchanged.

## Read only these
- `sed -n 1,175p src/aiplatform/aivault/suggested_edits.py`
- `sed -n '/^def front_matter/,/^def /p' src/aiplatform/vault/migrate.py`
- `sed -n '/^def split_front_matter/,/^def checklist/p' src/aiplatform/vault/notes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
