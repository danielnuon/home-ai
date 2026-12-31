---
id: mg4-migration-run
kind: feature
risk: R2
priority: 6
steps: 45
minutes: 30
data_class: public
depends_on: [mg4b-run-the-move]
allowed_paths:
  - src/aiplatform/vault/migration_run.py
  - tests/aiplatform/test_mg4_migration_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg4_migration_run.py tests/aiplatform/test_mg4b_run_the_move.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg4_migration_run.py
  - ruff format --check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg4_migration_run.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_run.py
  - pydoclint src/aiplatform/vault/migration_run.py
---
# Migration: the desk command

## Goal
Write the body of `main` in src/aiplatform/vault/migration_run.py exactly as its docstring says, and create tests/aiplatform/test_mg4_migration_run.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import cutover`, then `cutover.moved`). Replace the `_ = ...` and `_not_written(...)` lines of `main`. Then delete `_not_written` and the `NoReturn` import, which nothing uses any more.

How: `argparse` with `--apply` (`store_true`) and `--db`, `--root`, `--marker` (all `Path`). `--apply` without root prints `Migration stopped: --apply needs sudo` to stderr and returns 1 before `run` is called. Print the summary with `json.dumps(summary, indent=2)`. For a `migrate.MigrationError` the reason is its text; for `sqlite3.Error`, `OSError` and `subprocess.TimeoutExpired` it is `type(exc).__name__`.

## Tests
Patch `migration_run.run` and `os.geteuid`.
1. A dry run prints the summary as JSON, returns 0 and calls `run` with `apply=False` and the three default paths.
2. `--db`, `--root` and `--marker` reach `run` as `Path`.
3. `--apply` as root (0) calls `run` with `apply=True`.
4. `--apply` with `geteuid` returning 501 returns 1, prints the sudo sentence and never calls `run`.
5. A `MigrationError("There is no personal.db at that path.")` prints that reason and returns 1, with nothing on stdout.
6. Parametrized: `OSError("secret")`, `sqlite3.OperationalError("secret")` and `subprocess.TimeoutExpired(["secret"], 1)` print only the class name, never `secret`, and return 1.

## Read only these
- `sed -n 18,60p src/aiplatform/vault/migration_run.py`
- `sed -n '/^def main/,$p' src/aiplatform/vault/migration_run.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
