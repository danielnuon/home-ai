---
id: nl3b-recent-route
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
depends_on: [nl3a-recent-client]
allowed_paths:
  - src/control_center/backends/protocols.py
  - src/control_center/routes/vault.py
  - src/control_center/page_sources.py
  - src/control_center/build.py
  - tests/control_center/test_nl3b_recent_route.py
checks:
  - python -m pytest -q tests/control_center/test_nl3b_recent_route.py tests/control_center/test_vault_routes.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_nl3b_recent_route.py
  - ruff format --check src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_nl3b_recent_route.py
  - mypy --follow-imports=silent src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py
  - pydoclint src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py
---
# Brain server: GET /vault-recent/{folder}

## Goal
Serve the newest captures and drafts to Brain's pages. The client, the sample and the contract models already have `recent`.

1. src/control_center/backends/protocols.py: `def recent(self, folder: RecentFolder) -> RecentNotes` on `Vault`, after `today`, with a one-line docstring; import both names.
2. src/control_center/routes/vault.py: `GET /vault-recent/{folder}` with `folder: RecentFolder`, so any other word answers 422.
3. src/control_center/page_sources.py: `"vault.recent": "the vault's newest captures and drafts",` in `SOURCE_LABELS`, after `vault.today`.
4. src/control_center/build.py: add `"/vault-recent"` to the path tuple of the `/capture` area.

Create tests/control_center/test_nl3b_recent_route.py with the `client` fixture of tests/control_center/test_vault_routes.py.
- A capture posted to `/api/v1/capture` is in `/api/v1/vault-recent/captures` with its class and area.
- `/api/v1/vault-recent/drafts` answers 200 and `{"notes": []}`; `/api/v1/vault-recent/notes` answers 422.
- Live Brain with the vault service down answers 409 there: copy `_live` from the same file.

The web types come from this contract through Node, which your sandbox does not have: the reviewer regenerates `schema.d.ts`.

## Read only these
- `sed -n 1,50p src/control_center/routes/vault.py`
- `sed -n 136,148p src/control_center/backends/protocols.py`
- `sed -n 916,947p src/control_center/backends/protocols.py`
- `sed -n 243,251p src/control_center/page_sources.py`
- `sed -n 180,190p src/control_center/build.py`
- `sed -n 1,27p tests/control_center/test_vault_routes.py`
- `sed -n 130,157p tests/control_center/test_vault_routes.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
