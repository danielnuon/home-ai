---
id: ag17-brain-suggestions
kind: feature
risk: R2
priority: 70
steps: 100
minutes: 60
data_class: public
gates: [done:ag12-suggest-service, done:uc9-show-change-route]
allowed_paths:
  - src/control_center/backends/protocols.py
  - src/control_center/backends/vault_client.py
  - src/control_center/backends/mock/vault.py
  - src/control_center/backends/mock/atlas.py
  - tests/control_center/test_ag17_brain_suggestions.py
checks:
  - python -m pytest -q tests/control_center/test_ag17_brain_suggestions.py tests/control_center/test_vault_client.py tests/control_center/test_vault_routes.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/backends/protocols.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/mock/atlas.py tests/control_center/test_ag17_brain_suggestions.py
  - ruff format --check src/control_center/backends/protocols.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/mock/atlas.py tests/control_center/test_ag17_brain_suggestions.py
  - mypy --follow-imports=silent src/control_center/backends/protocols.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/mock/atlas.py
  - pydoclint src/control_center/backends/protocols.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/mock/atlas.py
---
# Brain server: ask the vault for suggestions

## Goal
The models `AtlasSuggestions`, `AtlasChanges` and their parts are already in src/control_center/contract/vault.py.
1. src/control_center/backends/protocols.py: on `Vault`, after `forget_change`: `suggestions(self) -> AtlasSuggestions` ("What Atlas proposes; nothing happens until the Owner approves."), `approve_suggestion(self, suggestion: str) -> str` ("Ask the gate for the card of one suggestion; its id, or `\"\"` when no gate is needed (mock)."), `dismiss_suggestion(self, suggestion: str, answer: str) -> None` ("Hide a suggestion for a week, or for good until its note changes."), `pause_atlas(self, paused: bool) -> None` ("Stop or restart looking for suggestions.") and `atlas_changes(self) -> AtlasChanges` ("What Atlas changed, newest first.").
2. src/control_center/backends/vault_client.py: they send `brain.suggestions`, `brain.approve_suggestion` (`suggestion`; the answer's `approval`), `brain.dismiss_suggestion` (`suggestion`, `answer`), `brain.pause_atlas` (`paused`) and `brain.atlas_did`.
3. src/control_center/backends/mock/vault.py: three made-up suggestions about the mock notes (a `note.edit` that gives `Clean the gutters` a new next step, a `note.done`, and a `note.create`), each with its exact lines. `approve_suggestion` makes the change on the mock notes at once through the class's own change list, with actor `atlas`, and answers `""`; `atlas_changes` lists those changes with `state`, `redo` and `edited` worked out from that list, and `blocked_by` always `""`. A dismissed or approved suggestion is gone; an unknown one is a RefusedError "That suggestion is gone.". `pause_atlas` keeps the flag. Put it in a new file src/control_center/backends/mock/atlas.py as a small class that `MockVault` uses, if `vault.py` would pass 400 lines.

## Tests
Create tests/control_center/test_ag17_brain_suggestions.py.
- `MockVault`: approve the first suggestion; the note shows the new next step, it isn't listed any more, `atlas_changes` has it as `done`; `undo_change` with its `change` puts the note back and it is `undone` with a `redo`; undoing the `redo` makes it `done` again.
- `MockVault`: dismiss, an unknown id, and pause.
- `AivaultVault` with `_ask` patched: each method sends exactly its operation and fields, and good answers become the models.
- A service answer with an extra field, and one with `state` `done` in a suggestion, are refused by the model.
- With the service down all five raise ConflictError.

## Read only these
- `sed -n '/^SuggestionId/,/^class JobNote/p' src/control_center/contract/vault.py`
- `grep -n 'def forget_change' -B12 -A6 src/control_center/backends/protocols.py src/control_center/backends/vault_client.py`
- `grep -n 'def __init__' -A25 src/control_center/backends/mock/vault.py`
- `grep -n 'def undo_change' -B4 -A40 src/control_center/backends/mock/vault.py`
- `sed -n '/^def _notes/,/^    }/p' src/control_center/backends/mock/vault.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
