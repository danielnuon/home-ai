---
id: cm1-vault-mounts
kind: feature
priority: 33
steps: 80
minutes: 35
data_class: public
allowed_paths:
  - src/aiplatform/tool_server/containers.py
  - tests/aiplatform/test_container_vault_mounts.py
checks:
  - python -m pytest -q tests/aiplatform/test_container_vault_mounts.py tests/aiplatform/test_isolation_tool_server.py
  - ruff check src/aiplatform/tool_server/containers.py tests/aiplatform/test_container_vault_mounts.py
  - mypy src/aiplatform/tool_server
---
# Containers: the vault mounts for one job (spec v2 7.1)

## Goal
Spec v2: "A container job gets only its class folder, mounted read-only through the existing
mount wrapper, plus its own drafts/ read-write." Add one pure function to `containers.py`
(after `git_guard_mounts`):

```python
VAULT_TARGET = "/vault"
VAULT_DRAFTS_TARGET = "/vault-drafts"
JOB_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def vault_mounts(root: Path, cls: DataClass, job: str) -> list[Mount]:
    """The read-only class folder and the job's own drafts folder for a container job.

    Args:
        root: The vault root (normally ``aiplatform.vault.layout.VAULT_ROOT``).
        cls: The job's class; only PUBLIC and INTERNAL jobs get vault mounts.
        job: The job id; its drafts go to ``<class>/drafts/<job>/``.

    Returns:
        ``[Mount(<root>/<class dir>, VAULT_TARGET, read_only=True),
        Mount(<root>/<class dir>/drafts/<job>, VAULT_DRAFTS_TARGET, read_only=False)]``.

    Raises:
        ValueError: A restricted class, a job id that doesn't match ``JOB_NAME_RE``, or a
            class with no ``drafts`` sub-folder (public has none: then return only the
            read-only mount, do not raise).
    """
```
Use `aiplatform.vault.layout.CLASS_DIRS` and `SUBDIRS` for folder names (public has no
`drafts`, so a public job gets the one read-only mount). The function does not touch the disk.
Also update the `Mount` class docstring to "A bind mount from ``work/``, ``cache/`` or a vault
class folder."

## Read only these
- `sed -n 1,70p src/aiplatform/tool_server/containers.py`
- `sed -n 15,40p src/aiplatform/vault/layout.py`

## Tests (`tests/aiplatform/test_container_vault_mounts.py`, about 7)
1. INTERNAL: two mounts, exact sources, targets and read_only flags.
2. PUBLIC: one read-only mount.
3. RESTRICTED raises ValueError.
4. Job ids `""`, `"../x"`, `"A"`, `"a/b"`, `"a" * 65`, `".x"` each raise ValueError.
5. Every source is under `root`, and the drafts source is under the class folder (assert with
   `Path.is_relative_to`).
