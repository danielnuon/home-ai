---
id: ag8-desk-offer
kind: feature
risk: R2
priority: 70
steps: 100
minutes: 60
data_class: public
gates: [done:ag1-suggestion-store, done:ag4-shown-lines, done:ag6-candidate-pick]
allowed_paths:
  - src/aiplatform/aivault/suggest_desk.py
  - tests/aiplatform/suggest_fixtures.py
  - tests/aiplatform/test_ag8_desk_offer.py
checks:
  - python -m pytest -q tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag8_desk_offer.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/suggest_desk.py tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag8_desk_offer.py
  - ruff format --check src/aiplatform/aivault/suggest_desk.py tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag8_desk_offer.py
  - mypy --follow-imports=silent src/aiplatform/aivault/suggest_desk.py
  - pydoclint src/aiplatform/aivault/suggest_desk.py
---
# Suggestions: take Atlas's offers within the limits

## Goal
Write the bodies this file marks with `_not_written("ag8-desk-offer")`, exactly as their docstrings say. They are `tidy`, `candidates` and `offer` of `SuggestDesk` in src/aiplatform/aivault/suggest_desk.py. Leave the other stubs alone. Everything runs under `self._lock`. Use the written functions of `suggestions`, `suggested_edits` and `changes`; import them as modules. An unexpected `OSError` from one record never stops the others.

## Tests
Create tests/aiplatform/test_ag8_desk_offer.py. Put the shared parts in tests/aiplatform/suggest_fixtures.py, which this task creates: a `desk` maker with the vault folders of the `vault` fixture (tests/aiplatform/test_aivault_service.py), a clock you can move, a fake `Approvals` that records its calls and can be told to refuse with a `GateRefusedError` code, a list as `audit`, and a `find` that answers a given list.
- Two good items: `stored` 2, both `open`, with the edits `suggested_edits.build` gives; no note changed.
- One good and one bad item (unknown kind, restricted class, an extra key, a two-line `why`, a `why` of 241 characters, a note that isn't there): `stored` 1, `left_out` 1, and the answer has no other key.
- `items` missing, `[]`, four items, a text: the fixed sentence.
- With 5 open, two good items give 1 and 1. The same kind and note twice in one offer gives one.
- `later` blocks its note for 7 days and not after; `never` blocks its kind only, until the note changes.
- A `done` suggestion whose note is back to its old text blocks the same kind; when the note has changed since, it doesn't.
- `tidy`: 14 days and a second drops an open one; an edited, a removed and an unreadable note drop it; `later` and `dropped` go after 30 days; `asked` and `done` stay.
- `candidates`: the watch list's text; `skip` holds the notes of open, asked and recent `later` ones by class; nothing while killed, while the pause file exists, or with 6 waiting, and then `find` isn't called.
- While killed or paused an offer stores nothing.

## Read only these
- `sed -n 1,48p src/aiplatform/aivault/suggest_desk.py`
- `sed -n '/^class SuggestDesk/,/    def listing/p' src/aiplatform/aivault/suggest_desk.py`
- `sed -n '/^class Suggestion:/,/^def _not_written/p' src/aiplatform/aivault/suggestions.py`
- `sed -n '/^class Built/,/^def _not_written/p' src/aiplatform/aivault/suggested_edits.py`
- `sed -n 18,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
