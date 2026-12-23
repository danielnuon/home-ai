---
id: pa2-acceptance-main
kind: feature
risk: R2
priority: 9
steps: 50
minutes: 30
data_class: public
depends_on: [pa1-acceptance-run]
allowed_paths:
  - src/aiplatform/vault/acceptance.py
  - tests/aiplatform/test_pa2_acceptance_main.py
checks:
  - python -m pytest -q tests/aiplatform/test_pa2_acceptance_main.py tests/aiplatform/test_pa1_acceptance_run.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa2_acceptance_main.py
  - ruff format --check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa2_acceptance_main.py
  - mypy --follow-imports=silent src/aiplatform/vault/acceptance.py
  - pydoclint src/aiplatform/vault/acceptance.py
---
# Phase 2 acceptance: the command

## Goal
Write the body of `main` in src/aiplatform/vault/acceptance.py exactly as its docstring says, and create tests/aiplatform/test_pa2_acceptance_main.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Delete `_not_written` and the `NoReturn` import too.

How: `argparse` with `--root` (default `VAULT_ROOT`) and `--socket` (default `client.DEFAULT_SOCKET` through `from aiplatform.aivault import client`), both `Path`. The token is `secrets.token_hex(8)`. Use `client.AivaultClient(args.socket)`, `time.monotonic` and `time.sleep`. As root, print `Run this as the Owner, not with sudo.` to stderr and return 1 before anything else. An `OSError` or `ValueError` from `run` prints `Could not make the test notes: <class name>` to stderr and returns 1.

## Tests
Patch `acceptance.run` and `os.geteuid`.
- Two passing checks, one with a detail: returns 0 and prints exactly `PASS  edit shows (2.1 s)` and `PASS  delete shows`.
- One failing check: returns 1 and its line starts with `FAIL  `.
- `geteuid` of 0: returns 1 and `run` is not called.
- `run` raising `PermissionError("secret")`: returns 1, stderr has `PermissionError` and not `secret`.
- `--root` and `--socket` reach `run`; two calls use different tokens of 16 characters.

## Read only these
- `cat src/aiplatform/vault/acceptance.py`
- `sed -n 1,20p src/aiplatform/aivault/client.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
