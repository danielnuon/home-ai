---
id: uc9-show-change-route
kind: feature
risk: R2
priority: 9
steps: 70
minutes: 45
data_class: public
gates: [done:uc7-undo-routes, done:uc8-show-change-op]
allowed_paths:
  - src/control_center/backends/vault_client.py
  - src/control_center/backends/mock/vault.py
  - src/control_center/backends/protocols.py
  - src/control_center/routes/vault.py
  - src/control_center/page_sources.py
  - tests/control_center/test_uc9_show_change.py
checks:
  - python -m pytest -q tests/control_center/test_uc9_show_change.py tests/control_center/test_uc6_undo_client.py tests/control_center/test_uc7_undo_routes.py tests/control_center/test_vault_routes.py tests/control_center/test_page_sources.py tests/control_center/test_page_source_labels.py
  - ruff check src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py tests/control_center/test_uc9_show_change.py
  - ruff format --check src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py tests/control_center/test_uc9_show_change.py
  - mypy --follow-imports=silent src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py
  - pydoclint src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py
---
# Brain server: show one change with its text

## Goal
The models `VaultChangeDetail` and `NoteVersions` are already in src/control_center/contract/vault.py.
1. src/control_center/backends/protocols.py: on `Vault`, after `changes`: `change(self, change: str, proof: str | None = None) -> VaultChangeDetail` ("One change with its notes' text before, after and now.").
2. src/control_center/backends/vault_client.py: it sends `brain.change` with `change`, and with `proof` only when it is not None, as `undo_change` does.
3. src/control_center/backends/mock/vault.py: the same from its own list of changes. `edited` is True when the note now is not what the change left; for an `undone` change, when it is neither the earlier nor the later text. An unknown id is the RefusedError `undo_change` gives.
4. src/control_center/routes/vault.py: `GET /vault-changes/{change}` answers `VaultChangeDetail`, with `change: ChangeId` and `step_up: StepUp = None`, passed on unchanged.
5. src/control_center/page_sources.py: `"vault.change": "one change to your notes",` in its alphabetical place.
No page shows this yet: the Owner looks at a picture first.

## Tests
Create tests/control_center/test_uc9_show_change.py, with the `client` fixture of tests/control_center/test_vault_client.py for the real service, a plain `MockVault`, and for the routes the `client` fixture of tests/control_center/test_vault_routes.py (import it under another name).
- On the real service and on the mock, parametrized: capture, show it (`before` None, `after` equal to `current`, `edited` False); undo it, show it again (`undone`, `current` None, `edited` False).
- On both, an unknown id: RefusedError.
- The proof reaches the service unchanged, and no `proof` key is sent without one (monkeypatch `_ask`).
- The route answers 200 with the text; the ids `x` and `chg-20260102-030405-A1B2C3` answer 422; the `X-Step-Up` header reaches `change` (monkeypatch the backend).
- `GET /api/v1/vault-changes` still holds no note text.
The reviewer regenerates `schema.d.ts`; your sandbox has no Node.

## Read only these
- `sed -n '/^ChangeId/,/^class JobNote/p' src/control_center/contract/vault.py`
- `sed -n '/^class Vault(/,/^class Ideas/p' src/control_center/backends/protocols.py`
- `sed -n '/    def capture(/,$p' src/control_center/backends/vault_client.py`
- `sed -n '/    def capture(/,$p' src/control_center/backends/mock/vault.py`
- `cat src/control_center/routes/vault.py`
- `grep -n 'vault' src/control_center/page_sources.py`
- `sed -n 1,42p tests/control_center/test_vault_client.py`
- `sed -n 1,30p tests/control_center/test_vault_routes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. An independent reviewer reads every line. This touches a protected path.

## Done when
Every check above passes in /work. Then submit.
