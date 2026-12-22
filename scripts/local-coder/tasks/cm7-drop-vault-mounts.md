---
id: cm7-drop-vault-mounts
kind: fix
risk: R1
priority: 20
steps: 40
minutes: 30
data_class: public
gates: [vault-no-mounts-merged]
allowed_paths:
  - src/aiplatform/tool_server/containers.py
  - tests/aiplatform/test_container_vault_mounts.py
checks:
  - '! grep -n "vault_mounts\|VAULT_TARGET\|VAULT_DRAFTS_TARGET\|JOB_NAME_RE" src/aiplatform/tool_server/containers.py'
  - test ! -e tests/aiplatform/test_container_vault_mounts.py
  - python -m pytest -q tests/aiplatform -k "container or proxy or isolation"
  - ruff check src/aiplatform/tool_server/containers.py
  - ruff format --check src/aiplatform/tool_server/containers.py
  - mypy --follow-imports=silent src/aiplatform/tool_server/containers.py
---
# Remove the unused container vault mount helper

## Goal
Containers never mount the vault. Jobs read and write notes only through the `aivault` service, and the Docker API proxy refuses every vault bind. So the helper is dead code. Remove it:

1. In src/aiplatform/tool_server/containers.py, delete `VAULT_TARGET`, `VAULT_DRAFTS_TARGET`, `JOB_NAME_RE` and the whole `vault_mounts` function. Then delete `import re` if nothing else in the file uses `re.`.
2. Delete tests/aiplatform/test_container_vault_mounts.py with `rm`.

Change nothing else. Keep `git_guard_mounts` and every other function as it is.

## Read only these
- `sed -n 1,20p src/aiplatform/tool_server/containers.py`
- `sed -n 64,115p src/aiplatform/tool_server/containers.py`
- `grep -n "re\." src/aiplatform/tool_server/containers.py`

## Boundaries
Only the listed paths. No new packages, no network, no private data.

## Done when
Every check above passes in /work. Then submit.
