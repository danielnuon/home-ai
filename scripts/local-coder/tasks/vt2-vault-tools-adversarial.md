---
id: vt2-vault-tools-adversarial
kind: test
priority: 33
depends_on: [vt1-vault-tools]
steps: 80
minutes: 35
data_class: public
allowed_paths:
  - tests/aiplatform/test_vault_tools_adversarial.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_tools_adversarial.py
  - ruff check tests/aiplatform/test_vault_tools_adversarial.py
  - ruff format --check tests/aiplatform/test_vault_tools_adversarial.py
---
# Vault tools: every class combination, and hostile arguments

## Goal
Tests only. Prove `class_for` against the full table, and that odd arguments never reach the
client. Create `tests/aiplatform/test_vault_tools_adversarial.py`. Do not change any `src/` file.

## Read only these
- `sed -n 1,90p src/aiplatform/tool_server/vault_tools.py` (rules and `class_for`).
- `sed -n 1,40p tests/aiplatform/test_vault_tools.py` (the fake client and identities).

## Tests to write
1. One parametrized test over every (workspace_class, clearance, cls, write, seen_restricted)
   combination with `workspace_class <= clearance` (3 x 3 x 3 x 2 x 2, skip the rest). Work out
   the expected answer in the test from the docstring rules with plain `if` statements, and
   assert `class_for` returns `cls` or raises `VaultToolError` to match.
2. `cls` values `"Internal"`, `" internal"`, `"internal\n"`, `None`, `1`, `True` are refused.
3. A refused call never calls the fake client (it records nothing).
4. `rel`, `folder`, `query`, `name`, `text` that are missing, `""`, `None` or a list are refused
   before the client is called.
5. Extra keys in `args` (for example `"op": "job.draft"`) are not passed to the client.
Give every test a one-line docstring and `-> None`. Run `ruff format` at the end.
