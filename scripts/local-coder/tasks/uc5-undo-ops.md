---
id: uc5-undo-ops
kind: feature
risk: R2
priority: 9
steps: 70
minutes: 45
data_class: public
depends_on: [uc4-journal-new-notes]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_uc5_undo_ops.py
checks:
  - python -m pytest -q tests/aiplatform/test_uc5_undo_ops.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_uc5_undo_ops.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_uc5_undo_ops.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py
  - pydoclint src/aiplatform/aivault/service.py
---
# Vault service: list, undo and forget changes

## Goal
Brain can list recent changes to notes, take one back, and remove a record with its text. In src/aiplatform/aivault/service.py:
1. `brain_changes(self, request: Json) -> Json`: `limit` is a whole number from 1 to `changes.RECENT_MAX` (that is the default; anything else, `True` included, is `bad_request`). Answer `{"changes": [...]}` from `changes.recent(self.root, BRAIN_CLASSES, limit)`: for each `id`, `at`, `actor`, `kind`, `cls` (lower case), `state`, `action`, `undoes` and `notes`, a list of `{"rel": ..., "change": "added" | "changed" | "removed"}`. Never a note's text, and never a restricted change.
2. `brain_undo(self, request: Json) -> Json`: `change` is text of at most 64 characters. `changes.load` it. For a restricted change, `self.stepped_up(request.get("proof"))` must be true, else `Refusal("step_up_required", "restricted notes need a passkey step-up")`. Then `changes.undo(self.root, <id>, actor="owner", now=datetime.now(UTC))`. Answer `{"change": <new id>, "cls": ..., "notes": [...]}` as above. A `changes.ChangeError` becomes `Refusal("refused", str(exc))`, and an `OSError` becomes `Refusal("refused", "The Mac couldn't write the note. Try again.")`, both `from None`.
3. `brain_forget(self, request: Json) -> Json`: the same `change`, `load` and passkey rule for a restricted change, then `changes.forget`. Answer `{"change": <the id>}`. A record that `load` can't read is refused like any `ChangeError`.
4. Add `"brain.changes"`, `"brain.undo"` and `"brain.forget"` to the Brain part of the table in `handle`, and nowhere else: no job and no model tool may undo or forget anything.
5. `AUDITED` already names `brain.undo` and `brain.forget`. In `_audit`, add `"change"` to the end of the keys whose value becomes the path, so the line says which change.
Use one private helper for the `notes` list and one that loads a change and checks the passkey.

## Tests
Create tests/aiplatform/test_uc5_undo_ops.py. Use `from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, vault  # noqa: F401`.
- Capture a note, list it, undo it by its id: the note is gone, and the list shows an `undo` and an `undone` capture.
- No answer of `brain.changes` holds the note's text.
- A restricted draft from `TOOLS` is not in the list. Undoing it without a proof, and with a proof the gate refuses, gives `step_up_required` and the draft stays; with a good proof (`redeem_view_proof` returning True) it is gone.
- `brain.forget`: the change leaves the list, the note stays, and undoing it is refused. A restricted one needs the proof.
- `TOOLS`, `OTHER` and a `jobs_uid` get `forbidden` for all three.
- A note edited by hand after the change: `refused`, and the edit stays. An unknown id: `refused`. A number as `change`: `bad_request`. The limits 0, 51, `True` and `"5"`: `bad_request`.
- An undo leaves one audit line with the change id and no path or text; a refused one too. A list leaves none.

## Read only these
- `sed -n '/^AREAS/,/^IDEAS_PER_DAY/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def stepped_up/,/    # --- Brain ---/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def brain_note(/,/    def brain_today(/p' src/aiplatform/aivault/service.py`
- `sed -n 1,95p src/aiplatform/aivault/changes.py`
- `sed -n '/^def recent/,/^def commit/p' src/aiplatform/aivault/changes.py`
- `sed -n 1,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
