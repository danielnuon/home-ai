---
id: vq2-search-client
kind: feature
risk: R2
priority: 8
steps: 70
minutes: 45
data_class: public
depends_on: [vq1-search-op]
allowed_paths:
  - src/control_center/contract/vault.py
  - src/control_center/backends/vault_client.py
  - src/control_center/backends/mock/vault.py
  - tests/control_center/test_vq2_search_client.py
checks:
  - python -m pytest -q tests/control_center/test_vq2_search_client.py tests/control_center/test_vault_client.py
  - ruff check src/control_center/contract/vault.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py tests/control_center/test_vq2_search_client.py
  - ruff format --check src/control_center/contract/vault.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py tests/control_center/test_vq2_search_client.py
  - mypy --follow-imports=silent src/control_center/contract/vault.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py
  - pydoclint src/control_center/contract/vault.py src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py
---
# Brain server: search notes through the vault client

## Goal
Let Brain's vault client ask for matching notes. The next task shows them.

1. src/control_center/contract/vault.py, after `VaultToday`: `class NoteHit(ContractModel)` with `rel: str`, `cls: VaultClass`, `title: str` and `snippet: str`; `class NoteHits(ContractModel)` with `hits: list[NoteHit]`. A docstring on each: public and internal notes only, best match first in each class; the snippet marks the words with `[` and `]`.
2. src/control_center/backends/vault_client.py: `search(self, query: str) -> NoteHits` sends `brain.search` with `query`, written like `today`.
3. src/control_center/backends/mock/vault.py: `search` returns the notes that hold every word of the query in their title or body, ignoring case; the snippet is the first 80 characters of the body. No words: no hits.

## Tests
Create tests/control_center/test_vq2_search_client.py. Import the `client` and `vault` fixtures from tests/control_center/test_vault_client.py as that file imports `vault`.
- `client.search("roof")` is a `NoteHits` that has the note titled Roof, with its class and path; `client.note(hit.cls, hit.rel)` opens it.
- `client.search("Secret")` has no hits, though the restricted note exists.
- A query of 201 characters raises `RefusedError`, and the words are not in the message.
- The mock: a word from a sample note's title finds it, a word in no note finds nothing, and "  " finds nothing.

## Read only these
- `grep -n 'class VaultToday' -B2 -A8 src/control_center/contract/vault.py`
- `sed -n 18,60p src/control_center/backends/vault_client.py`
- `sed -n 72,82p src/control_center/backends/vault_client.py`
- `sed -n 1,95p src/control_center/backends/mock/vault.py`
- `grep -n 'def note' -A30 src/control_center/backends/mock/vault.py`
- `sed -n 1,42p tests/control_center/test_vault_client.py`
- `sed -n 14,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py, or a constant or class docstring it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or the search words, in an error message or a log. A wrong answer here could show private notes: an independent reviewer reads every line.

## Done when
All checks pass.
