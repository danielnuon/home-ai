---
id: ag9-desk-approve
kind: feature
risk: R2
priority: 70
steps: 90
minutes: 55
data_class: public
depends_on: [ag8-desk-offer]
allowed_paths:
  - src/aiplatform/aivault/suggest_desk.py
  - tests/aiplatform/suggest_fixtures.py
  - tests/aiplatform/test_ag9_desk_approve.py
checks:
  - python -m pytest -q tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag9_desk_approve.py tests/aiplatform/test_ag8_desk_offer.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/suggest_desk.py tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag9_desk_approve.py
  - ruff format --check src/aiplatform/aivault/suggest_desk.py tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag9_desk_approve.py
  - mypy --follow-imports=silent src/aiplatform/aivault/suggest_desk.py
  - pydoclint src/aiplatform/aivault/suggest_desk.py
---
# Suggestions: list, approve, dismiss and pause

## Goal
Write the bodies this file marks with `_not_written("ag9-desk-approve")`, exactly as their docstrings say. They are `action_of` and the methods `listing`, `approve`, `dismiss` and `pause` of `SuggestDesk` in src/aiplatform/aivault/suggest_desk.py. Leave the other stubs alone. Everything runs under `self._lock`. `approve` only asks: it must not change a note, collect a token or decide anything.

## Tests
Create tests/aiplatform/test_ag9_desk_approve.py with the `desk` maker of tests/aiplatform/suggest_fixtures.py.
- `action_of`: exact value for one edit, with `hashlib` for the texts; a missing `before` is `""`; the note's text is nowhere in `json.dumps` of it; one changed character in `after` changes it.
- `listing`: the fields, the area's name, the lines, newest first; `done`, `later`, `never` and `dropped` ones aren't there. An `asked` one says `asked` for 30 seconds and `open` after.
- `approve`: the gate gets `action_of`, the state is `asked`, and no note changed. A second time gives the same approval id and no second request. After the note was edited, for an unknown id, a number as id and a dismissed one: "That suggestion is gone.", and the gate isn't asked.
- The gate refuses with `stopped`, then with `unreachable`; and `approvals` is None: each with its sentence, and the suggestion stays `open`.
- `dismiss` with `later` and `never`: the state, `moved`, no edits left. Another answer is refused; an `asked` one can't be dismissed for 30 seconds; after that it can, and a later approval at the gate changes nothing (its state isn't `asked`).
- `pause` True twice, then False twice: fine each time. `1` and a missing value are refused. The pause file as a link to a file outside: that file stays as it is.

## Read only these
- `sed -n 14,50p src/aiplatform/aivault/suggest_desk.py`
- `sed -n '/^def action_of/,/^class SuggestDesk/p' src/aiplatform/aivault/suggest_desk.py`
- `sed -n '/    def listing/,/    def apply_due/p' src/aiplatform/aivault/suggest_desk.py`
- `cat tests/aiplatform/suggest_fixtures.py`
- `sed -n '/^class Suggestion:/,/^def _not_written/p' src/aiplatform/aivault/suggestions.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
