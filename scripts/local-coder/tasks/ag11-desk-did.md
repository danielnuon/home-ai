---
id: ag11-desk-did
kind: feature
risk: R2
priority: 70
steps: 70
minutes: 45
data_class: public
depends_on: [ag10-desk-apply]
allowed_paths:
  - src/aiplatform/aivault/suggest_desk.py
  - tests/aiplatform/suggest_fixtures.py
  - tests/aiplatform/test_ag11_desk_did.py
checks:
  - python -m pytest -q tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag11_desk_did.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/suggest_desk.py tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag11_desk_did.py
  - ruff format --check src/aiplatform/aivault/suggest_desk.py tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag11_desk_did.py
  - mypy --follow-imports=silent src/aiplatform/aivault/suggest_desk.py
  - pydoclint src/aiplatform/aivault/suggest_desk.py
---
# Suggestions: what Atlas did

## Goal
Write the bodies this file marks with `_not_written("ag11-desk-did")`, exactly as their docstrings say. They are the methods `did` and `forget_change` of `SuggestDesk` in src/aiplatform/aivault/suggest_desk.py. No other stub is left after this one, so `_not_written` and its import go too. Load each change once.

## Tests
Create tests/aiplatform/test_ag11_desk_did.py with the `desk` maker of tests/aiplatform/suggest_fixtures.py. Make real changes with offer, approve and `apply_due`.
- One change: every field, `done`, not `edited`, `blocked_by` and `redo` empty.
- The note edited by hand: `edited`. Written back: not `edited`. Removed: `edited`.
- Two changes to one note: the older one has `blocked_by` with the newer one's title and isn't `edited`; after the newer one is undone, `blocked_by` is empty and it isn't `edited`.
- Undone with `changes.undo`: `undone`, and `redo` is the undo's id; undoing that makes it `done` again with an empty `redo`.
- A change whose journal record is gone isn't listed. 101 done ones give 100.
- `forget_change`: the suggestion's record is gone; `""` and another action's id do nothing.

## Read only these
- `sed -n '/    def did/,$p' src/aiplatform/aivault/suggest_desk.py`
- `sed -n '/    def listing/,/    def approve/p' src/aiplatform/aivault/suggest_desk.py`
- `cat tests/aiplatform/suggest_fixtures.py`
- `sed -n '/^class Change:/,/^def _not_written/p' src/aiplatform/aivault/changes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
