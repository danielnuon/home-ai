---
id: ag10-desk-apply
kind: feature
risk: R2
priority: 70
steps: 100
minutes: 60
data_class: public
depends_on: [ag9-desk-approve]
gates: [done:uc3-undo-change]
allowed_paths:
  - src/aiplatform/aivault/suggest_desk.py
  - tests/aiplatform/suggest_fixtures.py
  - tests/aiplatform/test_ag10_desk_apply.py
checks:
  - python -m pytest -q tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag10_desk_apply.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/suggest_desk.py tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag10_desk_apply.py
  - ruff format --check src/aiplatform/aivault/suggest_desk.py tests/aiplatform/suggest_fixtures.py tests/aiplatform/test_ag10_desk_apply.py
  - mypy --follow-imports=silent src/aiplatform/aivault/suggest_desk.py
  - pydoclint src/aiplatform/aivault/suggest_desk.py
---
# Suggestions: make the approved change

## Goal
Write the bodies this file marks with `_not_written("ag10-desk-apply")`, exactly as their docstrings say. It is the method `apply_due` of `SuggestDesk` in src/aiplatform/aivault/suggest_desk.py. Leave the stubs of `did` and `forget_change` alone. Split it into small private methods, one per step. The order is what keeps the Owner safe: no note may change before `redeem` has returned, and the action given to `redeem` is worked out again from the record on disk.

## Tests
Create tests/aiplatform/test_ag10_desk_apply.py with the `desk` maker of tests/aiplatform/suggest_fixtures.py.
- For each of the four kinds: offer, approve, let the fake gate hand over a token, `apply_due` gives 1, the note is what the listing showed, `changes.recent` has one change of actor `atlas` with the suggestion's id as `action`; then `changes.undo` puts every file back byte for byte. Walk `suggestions.KINDS` so that a new kind without a case fails.
- `redeem` answers `held` first: 0 and nothing changed, then 1 on the next call, and `collect` was called once.
- `collect` refuses with `not_approved`: still `asked` after 899 seconds, `open` with its problem after 901. With `collected` at once.
- `redeem` refuses with `changed`, `used` and `unreachable`: `open` with its problem, no file changed, and `changes.commit` is never called (monkeypatch it to fail).
- The note was edited after the approval: `dropped`, the edit stays.
- `changes.commit` raises OSError with a path in its text: `open`, and neither the problem nor the audit line holds the path.
- The save after the commit fails once (monkeypatch `suggestions.save`): the next call finds the change in the journal, makes it `done` and commits nothing again.
- One audit line for a change, a conflict and a failure, with the ids and no title, path or text; none while waiting.
- One suggestion raising an unexpected error doesn't stop the next. A dismissed one is never applied, even with an approved card.

## Read only these
- `sed -n '/    def apply_due/,/    def did/p' src/aiplatform/aivault/suggest_desk.py`
- `sed -n '/^class SuggestDesk/,/    def tidy/p' src/aiplatform/aivault/suggest_desk.py`
- `sed -n '/^class Approvals/,/^def _not_written/p' src/aiplatform/aivault/suggest_desk.py`
- `cat tests/aiplatform/suggest_fixtures.py`
- `sed -n '/^def commit/,/^    1. Check/p' src/aiplatform/aivault/changes.py`
- `sed -n 9,20p src/aiplatform/approval_gate/client.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
