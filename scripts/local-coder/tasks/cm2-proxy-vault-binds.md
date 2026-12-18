---
id: cm2-proxy-vault-binds
kind: feature
priority: 34
steps: 110
minutes: 50
data_class: public
gates: [done:cm1-vault-mounts]
allowed_paths:
  - src/aiplatform/docker_api_proxy/rules.py
  - tests/aiplatform/test_docker_proxy_vault_binds.py
checks:
  - python -m pytest -q tests/aiplatform/test_docker_proxy_vault_binds.py tests/aiplatform/test_isolation_tool_server.py
  - python -m pytest -q tests/aiplatform -k "docker or proxy"
  - ruff check src/aiplatform/docker_api_proxy tests/aiplatform/test_docker_proxy_vault_binds.py
  - mypy src/aiplatform/docker_api_proxy
---
# Docker API proxy: allow only the vault mounts cm1 builds

## Goal
Security-critical: the proxy refuses any bind outside `work/` and `cache/`. Let through exactly
the mounts `aiplatform.tool_server.containers.vault_mounts` makes, and nothing wider.

In `_check_mounts`, a bind whose source is not under work/ or cache/ is allowed only when ALL
of these hold (otherwise keep today's refusal message):
- the source, after `os.path.normpath`, equals `<VAULT_ROOT>/public` or `<VAULT_ROOT>/internal`
  and the bind is read-only (`:ro` in `Binds`, or `ReadOnly: true` in `Mounts`) and its target
  is `VAULT_TARGET`; or
- the source equals `<VAULT_ROOT>/internal/drafts/<job>` where `<job>` matches
  `containers.JOB_NAME_RE`, and its target is `VAULT_DRAFTS_TARGET`.
- the source string has no `..` part and normpath does not change it (refuse otherwise).
- `restricted`, `inbox-untrusted`, `_system`, the vault root itself, and any deeper path under
  public/ or internal/ (other than the drafts rule) are refused.
- at most one vault class may be mounted per container: a body binding both public and internal
  folders is refused.

Add a module constant `VAULT_ROOT = aiplatform.vault.layout.VAULT_ROOT` so tests can patch it.
Import `VAULT_TARGET`, `VAULT_DRAFTS_TARGET` and `JOB_NAME_RE` from containers. Do not change
`check_create`'s signature. NEVER edit any test file other than the new one.

## Read only these
- `sed -n 205,240p src/aiplatform/docker_api_proxy/rules.py`
- `grep -n "^from\|^import" src/aiplatform/docker_api_proxy/rules.py`
- `grep -n "VAULT_TARGET\|VAULT_DRAFTS_TARGET\|JOB_NAME_RE\|def vault_mounts" src/aiplatform/tool_server/containers.py`
- `grep -n "def test_\|check_create(" tests/aiplatform/test_isolation_tool_server.py | head -20` (how bodies are built in tests)

## Tests (`tests/aiplatform/test_docker_proxy_vault_binds.py`, about 12, adversarial)
Patch `rules.VAULT_ROOT` to a temp path. Build bodies from `vault_mounts(...)` +
`container_body`-style `Binds` strings.
1. The INTERNAL pair from `vault_mounts` passes; the PUBLIC single mount passes.
2. Refused: class folder bound `:rw`; restricted folder `:ro`; inbox-untrusted; `_system`; the
   vault root; `internal/notes` `:ro`; `internal/drafts` (no job) `:rw`;
   `internal/drafts/x/../../restricted`; `internal/drafts/Bad_Job`; `public/drafts/x`;
   drafts bound at target `/vault`; public and internal both in one body; a `Mounts` entry of
   type `volume` naming the vault.
3. Work/cache binds still pass exactly as before.
