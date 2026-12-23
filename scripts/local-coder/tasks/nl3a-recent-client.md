---
id: nl3a-recent-client
kind: feature
risk: R2
priority: 8
steps: 70
minutes: 45
data_class: public
depends_on: [nl2-recent-op]
allowed_paths:
  - src/control_center/contract/vault.py
  - src/control_center/backends/vault_client.py
  - src/control_center/backends/mock/vault.py
  - tests/control_center/test_nl3a_recent_client.py
checks:
  - python -m pytest -q tests/control_center/test_nl3a_recent_client.py tests/control_center/test_vault_client.py
  - ruff check src/control_center/contract/vault.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py tests/control_center/test_nl3a_recent_client.py
  - ruff format --check src/control_center/contract/vault.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py tests/control_center/test_nl3a_recent_client.py
  - mypy --follow-imports=silent src/control_center/contract/vault.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py
  - pydoclint src/control_center/contract/vault.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py
---
# Brain server: the recent notes contract, client and sample

## Goal
Let Brain's vault client ask for the newest captures and drafts. The next task adds the route.

1. src/control_center/contract/vault.py, after `VaultToday`: `RecentFolder = Literal["captures", "drafts"]`; `class RecentNote(ContractModel)` with `rel: str`, `cls: VaultClass`, `title: str`, `area: str` and `written: datetime`; `class RecentNotes(ContractModel)` with `notes: list[RecentNote]`. A docstring on each class: newest first, at most 30, public and internal only.
2. src/control_center/backends/vault_client.py: `recent(self, folder: RecentFolder) -> RecentNotes` sends `brain.recent` with `folder`, written like `today`.
3. src/control_center/backends/mock/vault.py: `recent` returns its notes whose path starts with `folder + "/"`, newest first; the path starts with the time, so sort by `rel` in reverse. `written` is `self._updated`, `area` is the note's area or `""`.

Create tests/control_center/test_nl3a_recent_client.py. Import the `client` and `vault` fixtures' names from tests/control_center/test_vault_client.py as that file imports `vault`.
- Write a note in `internal/drafts/` and one in `restricted/drafts/`, call `vault.refresh()`: `client.recent("drafts")` is a `RecentNotes` with the first and not the second.
- A capture made with `client.capture(...)`, then `vault.refresh()`: `client.recent("captures")` has it, with its class and area.
- The mock: two captures give two entries under `captures`, and none under `drafts`.

## Read only these
- `sed -n 1,28p src/control_center/contract/vault.py`
- `grep -n "class VaultToday" -A8 src/control_center/contract/vault.py`
- `sed -n 18,30p src/control_center/backends/vault_client.py`
- `sed -n 72,82p src/control_center/backends/vault_client.py`
- `sed -n 1,95p src/control_center/backends/mock/vault.py`
- `grep -n "def today" -A32 src/control_center/backends/mock/vault.py`
- `sed -n 1,42p tests/control_center/test_vault_client.py`
- `sed -n 14,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
