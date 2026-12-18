---
id: vt1-vault-tools
kind: feature
priority: 30
steps: 90
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/tool_server/vault_tools.py
  - tests/aiplatform/test_vault_tools.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_tools.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/tool_server/vault_tools.py tests/aiplatform/test_vault_tools.py
  - ruff format --check src/aiplatform/tool_server/vault_tools.py tests/aiplatform/test_vault_tools.py
  - mypy src/aiplatform/tool_server/vault_tools.py
---
# Vault tools for agents: write `class_for` and the four handlers

## Goal
Fill in `class_for`, `VaultTools.read`, `VaultTools.list`, `VaultTools.search` and
`VaultTools.draft` in `src/aiplatform/tool_server/vault_tools.py` exactly as the docstrings say.
This is security code: follow the steps in `class_for`'s docstring in that order, with no
shortcuts. Then delete `_not_written`, the `NoReturn` import and the `_ = (...)` lines. Create
`tests/aiplatform/test_vault_tools.py` with about 10 tests.

## Read only these
- `cat src/aiplatform/tool_server/vault_tools.py` (about 140 lines).
- `grep -n "class VaultCallError" -A16 src/aiplatform/aivault/client.py`
- `grep -n "class DataClass" -A6 src/aiplatform/tool_server/identity.py`
- `grep -n "^class Identity" -A30 src/aiplatform/tool_server/identity.py`

## Rules
- Do not change docstrings, signatures, constants or the module docstring. They are pinned.
- `class_for`: read `args.get("cls")`; it must be a `str` and a key of `CLASS_BY_NAME` (check
  `isinstance` first, so a list or dict never reaches the dict lookup). Compare classes as
  `DataClass` values (`>`, `<`, `!=`).
- Each handler: `cls = class_for(who, args, write=<"notes.draft" in WRITE_TOOLS for draft, else False>)`,
  then call the client inside `try`, and turn `VaultCallError` into
  `VaultToolError(f"{exc.code}: {exc.message}")` with `from exc`.
- `search`: `limit = args.get("limit", SEARCH_LIMIT)`; refuse unless
  `isinstance(limit, int) and not isinstance(limit, bool) and 1 <= limit <= 50`.

## Tests to write
Use a fake client: a small class with `read`, `list`, `search`, `draft` methods that record
their arguments and return `{"ok_from": "<method>"}`, and pass it as `VaultTools(fake)` (add
`# type: ignore[arg-type]` there). Make identities with
`Identity(agent="a", profile="P01", workspace="w", workspace_class=..., clearance=..., principals=frozenset())`
(check the field names in identity.py; give every required field).
1. Internal job, internal clearance: `notes.read` with `cls="internal"` calls `fake.read(DataClass.INTERNAL, rel)`.
2. Internal job: reading `cls="restricted"` is refused even with restricted clearance.
3. Public job: reading `cls="internal"` is refused.
4. Reading below the job's class (internal job, `cls="public"`) is allowed.
5. `cls` missing, `"secret"`, `["internal"]` and `{}` are each refused with `VaultToolError`.
6. Draft from an internal job to `public` is refused; to `internal` is allowed.
7. Draft from an internal job with internal clearance to `restricted` is refused (clearance).
8. Draft with `seen_restricted=True` to `internal` is refused; to `restricted` (restricted
   clearance, restricted job) is allowed.
9. `notes.search` limit `0`, `51`, `True` and `"5"` are refused; no limit sends `SEARCH_LIMIT`.
10. A fake whose `read` raises `VaultCallError("not_found", "No such note.")` gives
    `VaultToolError` with message `"not_found: No such note."`.
Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.
