---
id: uc7-undo-routes
kind: feature
risk: R2
priority: 9
steps: 50
minutes: 35
data_class: public
depends_on: [uc6-undo-client]
allowed_paths:
  - src/control_center/routes/vault.py
  - src/control_center/page_sources.py
  - src/control_center/build.py
  - tests/control_center/test_uc7_undo_routes.py
checks:
  - python -m pytest -q tests/control_center/test_uc7_undo_routes.py tests/control_center/test_vault_routes.py tests/control_center/test_page_sources.py tests/control_center/test_page_source_labels.py
  - ruff check src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_uc7_undo_routes.py
  - ruff format --check src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_uc7_undo_routes.py
  - mypy --follow-imports=silent src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py
  - pydoclint src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py
---
# Brain server: routes for changes, undo and forget

## Goal
1. src/control_center/routes/vault.py: `GET /vault-changes` answers `VaultChanges`. `POST /vault-changes/{change}/undo` answers `UndoResult`. `POST /vault-changes/{change}/forget` answers nothing, with status 204. In both, `change: ChangeId` (from the contract, so a malformed id answers 422) and `step_up: StepUp = None`, passed on unchanged.
2. src/control_center/page_sources.py: `"vault.changes": "changes made to your notes",`, `"vault.forget_change": "removing a change's record",` and `"vault.undo_change": "undoing a change to your notes",` in their alphabetical places.
3. src/control_center/build.py: add `"/vault-changes"` to the path tuple of the `/capture` area. Change no page's state and no text.
No page shows this yet: the Owner looks at a picture first.

## Tests
Create tests/control_center/test_uc7_undo_routes.py with the `client` fixture of tests/control_center/test_vault_routes.py.
- A capture posted to `/api/v1/capture` is in `/api/v1/vault-changes`; its undo answers 200 and `/api/v1/notes/...` then answers 404; a second undo answers the status the other routes use for a RefusedError.
- Forget answers 204 with an empty body, and the change is no longer listed.
- The ids `x`, `chg-1` and `chg-20260102-030405-A1B2C3` answer 422 on both POST routes.
- The `X-Step-Up` header reaches `undo_change` and `forget_change` (monkeypatch the backend).
- Live Brain with the vault service down answers 409 on all three: copy `_live` from tests/control_center/test_vault_routes.py.
The reviewer regenerates `schema.d.ts`; your sandbox has no Node.

## Read only these
- `cat src/control_center/routes/vault.py`
- `sed -n '/^ChangeId/,/^class JobNote/p' src/control_center/contract/vault.py`
- `grep -n 'vault' src/control_center/page_sources.py`
- `grep -n '"/capture"' -B6 -A6 src/control_center/build.py`
- `sed -n 1,30p tests/control_center/test_vault_routes.py`
- `grep -n 'def _live' -A28 tests/control_center/test_vault_routes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. An independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
