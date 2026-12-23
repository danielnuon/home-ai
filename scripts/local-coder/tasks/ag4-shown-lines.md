---
id: ag4-shown-lines
kind: feature
risk: R2
priority: 70
steps: 60
minutes: 40
data_class: public
depends_on: [ag3-suggested-edits]
allowed_paths:
  - src/aiplatform/aivault/suggested_edits.py
  - tests/aiplatform/test_ag4_shown_lines.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag4_shown_lines.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/suggested_edits.py tests/aiplatform/test_ag4_shown_lines.py
  - ruff format --check src/aiplatform/aivault/suggested_edits.py tests/aiplatform/test_ag4_shown_lines.py
  - mypy --follow-imports=silent src/aiplatform/aivault/suggested_edits.py
  - pydoclint src/aiplatform/aivault/suggested_edits.py
---
# Suggestions: show every changed line

## Goal
Write the bodies this file marks with `_not_written("ag4-shown-lines")`, exactly as their docstrings say. It is `shown` in src/aiplatform/aivault/suggested_edits.py. No other stub is left after this one, so `_not_written` and the import it needs go too.

## Tests
Create tests/aiplatform/test_ag4_shown_lines.py.
- A changed `due` line: one `changed` note, `removed` is the old line and `added` the new one, and nothing else.
- A new note: `added`, every line of it. A removed one: `removed`, every line.
- A filed capture (new path, then the old path removed, same file name): one `moved` note with `came_from` and only the front matter lines that differ. The same two edits the other way round give one too.
- An added and a removed note with different names stay two.
- The title comes from the `# ` line of the text after; a note with broken front matter gets its file name without `.md`.
- A Hypothesis test (`max_examples=100`) over two texts made of short lines: taking the lines of `removed` out of the old text's lines (as a multiset) and adding those of `added` gives the new text's lines.

## Read only these
- `sed -n '/^def shown/,$p' src/aiplatform/aivault/suggested_edits.py`
- `sed -n '/^class Edit/,/^@dataclass/p' src/aiplatform/aivault/changes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
