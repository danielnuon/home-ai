---
id: uc6-undo-client
kind: feature
risk: R2
priority: 9
steps: 80
minutes: 50
data_class: public
gates: [done:uc5-undo-ops, done:fc3-file-route]
allowed_paths:
  - src/control_center/backends/vault_client.py
  - src/control_center/backends/mock/vault.py
  - src/control_center/backends/protocols.py
  - tests/control_center/test_uc6_undo_client.py
checks:
  - python -m pytest -q tests/control_center/test_uc6_undo_client.py tests/control_center/test_vault_client.py tests/control_center/test_vault_routes.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py tests/control_center/test_uc6_undo_client.py
  - ruff format --check src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py tests/control_center/test_uc6_undo_client.py
  - mypy --follow-imports=silent src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py
  - pydoclint src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py
---
# Brain server: ask the vault for changes, undo and forget

## Goal
The models `VaultChange`, `VaultChanges`, `ChangedNote` and `UndoResult` are already in src/control_center/contract/vault.py.
1. src/control_center/backends/protocols.py: three methods on `Vault`, after `file_capture`: `changes(self) -> VaultChanges` ("The newest changes to public and internal notes."), `undo_change(self, change: str, proof: str | None = None) -> UndoResult` ("Take one change back; `RefusedError` when a note was edited since.") and `forget_change(self, change: str, proof: str | None = None) -> None` ("Remove one change's record; it can't be undone after that.").
2. src/control_center/backends/vault_client.py: they send `brain.changes`, `brain.undo` and `brain.forget`, the last two with `change`, and with `proof` only when it is not None, as `note` does.
3. src/control_center/backends/mock/vault.py: a list of changes, each with the notes it touched before and after, as copies (None when a note was not there). `capture` and `file_capture` add one; `file_capture` answers its id. `undo_change` refuses when a touched note is not what the change left, else puts the earlier notes back, marks the change `undone` and adds an `undo` change; an undo of an undo makes the first one `done` again. An unknown id is a RefusedError "That change isn't recorded.", a second undo "That change was already undone.". Ids look like `chg-20260102-030405-a1b2c3`, from the time and `secrets.token_hex(3)`. A restricted change can't exist here. Keep it in a few small private methods.

## Tests
Create tests/control_center/test_uc6_undo_client.py with the `client` fixture of tests/control_center/test_vault_client.py, for the real service, and a plain `MockVault`.
- Run these on both, parametrized: capture, `changes()` lists it with kind `capture` and one `added` note, undo it, the note is gone, and the list has an `undo` and an `undone` change; undo that undo, and the note is back.
- On both: file a capture and undo it; the capture is back with its text. Undoing the capture while it is filed: RefusedError.
- On both: undoing twice, and an unknown id: RefusedError. After `forget_change` the change is not listed, and undoing it is refused.
- The proof reaches the service unchanged, and no `proof` key is sent without one (monkeypatch `_ask`).
- With the service down, all three raise ConflictError.

## Read only these
- `sed -n '/^FileKind/,/^class JobNote/p' src/control_center/contract/vault.py`
- `sed -n '/^class Vault(/,/^class Ideas/p' src/control_center/backends/protocols.py`
- `cat src/control_center/backends/vault_client.py`
- `grep -n 'def __init__' -A25 src/control_center/backends/mock/vault.py`
- `sed -n '/    def capture(/,$p' src/control_center/backends/mock/vault.py`
- `sed -n 1,42p tests/control_center/test_vault_client.py`
- `sed -n '/    def brain_changes/,/    # --- jobs ---/p' src/aiplatform/aivault/service.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. An independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
