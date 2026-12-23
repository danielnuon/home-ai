---
id: fc2-file-op
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
gates: [done:fc1c-filing-edits, done:uc5-undo-ops, done:nl2-recent-op, done:vs5-restricted-cards, done:ve9-content-digest]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_fc2_file_op.py
checks:
  - python -m pytest -q tests/aiplatform/test_fc2_file_op.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_fc2_file_op.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_fc2_file_op.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py
  - pydoclint src/aiplatform/aivault/service.py
---
# Vault service: brain.file

## Goal
Let Brain ask for one capture to be filed. In src/aiplatform/aivault/service.py:
1. A method `brain_file(self, request: Json) -> Json` on `VaultService`, after `_captures_on`. Read `cls = _cls(request, BRAIN_CLASSES)`, `area` (`_text`, 64), `rel` (`_text`, 1024), `kind` (`_text`, 16) and `due` (`_text`, 10, `""` when the key is missing). An area whose class in `AREAS` is not `cls` raises the same refusal as in `brain_capture`.
2. `edits = filing.filing_edits(self.root, cls, rel, kind, area, due)`, then `changes.commit(self.root, cls, edits, actor="owner", kind="file", now=datetime.now(UTC))`. A `filing.FilingError` becomes `Refusal("refused", str(exc))`, a `changes.ChangeConflictError` becomes `Refusal("refused", "The capture changed, or a note with that name is already there.")`, another `changes.ChangeError` becomes `Refusal("refused", str(exc))`, `FileNotFoundError` becomes `Refusal("not_found", "That capture isn't there any more.")`, and any other `OSError` becomes `Refusal("refused", "The Mac couldn't write the note. Try again.")`, all `from None`. Return `{"rel": edits[0].rel, "cls": cls.name.lower(), "change": <the change's id>}`.
3. Add `"brain.file"` to the Brain part of the table in `handle`, and nowhere else.
4. `AUDITED` already names `brain.file`, so `handle` writes its audit line. Leave `AUDITED` alone.
5. Add `filing` to the import line that already has `changes`.

## Tests
Create tests/aiplatform/test_fc2_file_op.py. Use `from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, _note, vault  # noqa: F401`.
- Capture a note with `brain.capture`, file it as a task due today, call `vault.refresh()`: `brain.today` lists it under due soon and the capture's path answers `not_found`.
- The answer's `change` given to `brain.undo` puts the capture back with its old text.
- `TOOLS`, `OTHER` and a `jobs_uid` get `forbidden`.
- `cls` restricted gives `step_up_required`; the areas `health` and `nowhere` give `refused`; a missing `rel` gives `bad_request`. The capture stays.
- A capture that is gone gives `not_found`; a taken name gives `refused`; `changes.commit` raising OSError with a path in its text gives the fixed sentence without it.
- A filing and a refused one each leave one audit line with the capture's path and no title or text.

## Read only these
- `sed -n '/^AREAS/,/^IDEAS_PER_DAY/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def handle(/,/    # --- Brain ---/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def brain_capture(/,/    # --- jobs ---/p' src/aiplatform/aivault/service.py`
- `sed -n '/^def filing_edits/,/Args:/p' src/aiplatform/aivault/filing.py`
- `sed -n '/^def commit/,/^    Args:/p' src/aiplatform/aivault/changes.py`
- `sed -n 1,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
