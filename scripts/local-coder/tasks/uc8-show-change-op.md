---
id: uc8-show-change-op
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [uc5-undo-ops]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_uc8_show_change.py
checks:
  - python -m pytest -q tests/aiplatform/test_uc8_show_change.py tests/aiplatform/test_uc5_undo_ops.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_uc8_show_change.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_uc8_show_change.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py
  - pydoclint src/aiplatform/aivault/service.py
---
# Vault service: show one change with its text

## Goal
The Owner sees what a change did before undoing it. In src/aiplatform/aivault/service.py:
1. `brain_change(self, request: Json) -> Json`: load the change with the helper `brain_undo` uses, so the id check, the errors and the passkey rule for a restricted change are the same. No note is read before that check passes.
2. Answer `id`, `at`, `actor`, `kind`, `cls` (lower case), `state`, `action`, `undoes` as `brain.changes` does, and `notes`: for each edit `rel`, `change` (`added`, `changed` or `removed`), `before`, `after`, `current` and `edited`.
3. `current` is `changes.read_note(self.root, <the change's class>, rel)`. When that raises `changes.ChangeError` or `OSError`, `current` is None and `edited` is True, and the rest is still answered.
4. Otherwise `edited` is True when `current` is not what the change left: for state `done`, `current != after`; for `started` and `undone`, `current` is neither `before` nor `after`.
5. Add `"brain.change"` to the Brain part of the table in `handle`, and nowhere else. It is a read, so it stays out of `AUDITED`.
Put the notes in one private helper. Change nothing in the answer of `brain.changes`: it never holds text.

## Tests
Create tests/aiplatform/test_uc8_show_change.py. Use `from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, vault  # noqa: F401`.
- Capture a note: `added`, `before` None, `after` and `current` the file's exact text, `edited` False.
- Edit the file by hand: `current` is the new text, `after` the old one, `edited` True. Write the first text back: `edited` False. Remove the file: `current` None, `edited` True.
- Undo the capture: the capture is `undone`, `current` None, `edited` False. The undo itself is `removed`, with `before` the text and `after` None.
- The note replaced by a symbolic link to a file outside the vault: `current` None, `edited` True, and the outside file's text is nowhere in the answer.
- A restricted draft from `TOOLS`: without a proof and with a refused one `step_up_required`, and `changes.read_note` is not called (monkeypatch it to fail); with a good proof the text is there.
- `TOOLS`, `OTHER` and a `jobs_uid` get `forbidden`. An unknown id: `refused`. A number as `change`: `bad_request`.
- It leaves no audit line.

## Read only these
- `sed -n '/    def brain_changes(/,/    def brain_forget(/p' src/aiplatform/aivault/service.py`
- `grep -n '_undo\|_change\|"brain.undo"' src/aiplatform/aivault/service.py`
- `sed -n '/^class Edit/,/^def _not_written/p' src/aiplatform/aivault/changes.py`
- `sed -n '/^def read_note/,/^def save/p' src/aiplatform/aivault/changes.py`
- `sed -n 1,42p tests/aiplatform/test_aivault_service.py`
- `cat tests/aiplatform/test_uc5_undo_ops.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. An independent reviewer reads every line. This touches a protected path.

## Done when
Every check above passes in /work. Then submit.
