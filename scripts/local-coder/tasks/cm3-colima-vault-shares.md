---
id: cm3-colima-vault-shares
kind: feature
priority: 35
steps: 100
minutes: 45
data_class: public
gates: [done:cm2-proxy-vault-binds]
allowed_paths:
  - src/aiplatform/isolation/colima.py
  - config/colima.yaml
  - tests/aiplatform/test_colima_vault_shares.py
checks:
  - python -m pytest -q tests/aiplatform/test_colima_vault_shares.py
  - python -m pytest -q tests/aiplatform -k colima
  - ruff check src/aiplatform/isolation/colima.py tests/aiplatform/test_colima_vault_shares.py
  - mypy src/aiplatform/isolation
---
# Colima: share the public and internal vault folders with the VM

## Goal
Containers run in the Colima VM, which sees only the folders `colima.yaml` mounts (today
work/ and cache/). For cm1/cm2's vault mounts to work, the VM must also see:
- `<VAULT_ROOT>/public` (writable: false)
- `<VAULT_ROOT>/internal` (writable: true, so a job's `internal/drafts/<job>/` can be written;
  the proxy rule from cm2 keeps the class folder itself read-only in containers)

Change `render_config` to add those two entries after cache/ (use
`aiplatform.vault.layout.VAULT_ROOT` and `CLASS_DIRS`), and `check_config` to accept exactly
those two extra locations with exactly those writable values (anything else, including
`restricted`, `inbox-untrusted`, the vault root or a writable public share, stays a problem).
Regenerate `config/colima.yaml` by running `python -c "from aiplatform.isolation.colima import
...; print(render_config(...))"` the way the existing tests build settings, so the file matches
`render_config` byte for byte. Update the module docstring's mount sentence to name the vault
shares. Restarting Colima on the Mac is a desk step, not part of this task.

## Read only these
- `sed -n 1,32p src/aiplatform/isolation/colima.py` and `sed -n 89,165p src/aiplatform/isolation/colima.py`
- `grep -n "render_config\|check_config\|ColimaSettings(" tests/aiplatform/*.py | head -20`

## Tests (`tests/aiplatform/test_colima_vault_shares.py`, about 7)
1. The rendered config lists work, cache, vault public (not writable), vault internal
   (writable), in that order, and nothing else.
2. `check_config` on the rendered text returns [].
3. `check_config` reports a problem for: restricted shared; inbox-untrusted shared; vault root
   shared; public writable; internal missing `writable`.
4. `config/colima.yaml` in the repo equals the render for the repo's settings.
