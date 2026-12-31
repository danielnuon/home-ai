---
id: uc5a-list-changes
kind: feature
risk: R2
priority: 9
steps: 45
minutes: 30
data_class: public
depends_on: [uc4-journal-new-notes]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_uc5a_list_changes.py
checks:
  - python -m pytest -q tests/aiplatform/test_uc5a_list_changes.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_uc5a_list_changes.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_uc5a_list_changes.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py
  - pydoclint src/aiplatform/aivault/service.py
---
# Vault service: list recent changes

## Goal
Brain can list the recent changes to notes. In src/aiplatform/aivault/service.py:
1. A private function `_changed_notes(change: changes.Change) -> list[Json]`: for each edit `{"rel": ..., "change": "added" | "changed" | "removed"}` (no `before` is added, no `after` is removed). Never a note's text.
2. `brain_changes(self, request: Json) -> Json`: `limit` is a whole number from 1 to `changes.RECENT_MAX`, which is also the default; anything else, `True` included, is `Refusal("bad_request", "limit must be a whole number from 1 to 50")`. Answer `{"changes": [...]}` from `changes.recent(self.root, BRAIN_CLASSES, limit)`: for each `id`, `at`, `actor`, `kind`, `cls` (lower case), `state`, `action`, `undoes` and `notes` from the helper. An `OSError` is `Refusal("refused", "The Mac couldn't read the changes. Try again.")`, `from None`.
3. Add `"brain.changes"` to the Brain part of the table in `handle`, and nowhere else.

## Tests
Create tests/aiplatform/test_uc5a_list_changes.py. Use `from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, vault  # noqa: F401`.
- Two captures: newest first, with every field right, and `limit` 1 gives one.
- No answer holds the note's text (search the `json.dumps` of it).
- A replaced and a removed note, committed with `changes.commit`, show `changed` and `removed`.
- A restricted draft from `TOOLS` is not in the list.
- `TOOLS`, `OTHER` and a `jobs_uid` get `forbidden`.
- The limits 0, 51, `True` and `"5"`: `bad_request`.
- `_system/changes` is a link to another folder: `refused`, and the answer holds no path.
- A list leaves no audit line.

## Read only these
- `sed -n '/^AREAS/,/^IDEAS_PER_DAY/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def brain_note(/,/    def brain_today(/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def handle(/,/    def _audit(/p' src/aiplatform/aivault/service.py`
- `sed -n '/^class Edit/,/^_lock/p' src/aiplatform/aivault/changes.py`
- `sed -n '/^def recent/,/^def _stamp/p' src/aiplatform/aivault/changes.py`
- `sed -n 1,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
