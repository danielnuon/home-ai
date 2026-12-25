---
id: ad11-integrator-check
kind: feature
risk: R2
priority: 30
steps: 60
minutes: 40
data_class: public
depends_on: [ad9a-directed]
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_ad11_integrator_check.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad11_integrator_check.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_ad11_integrator_check.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_ad11_integrator_check.py
  - mypy --follow-imports=silent scripts/local-coder/integrator.py
---
# Integrator: refuse Atlas's work without a verdict

## Goal
The integrator checks for itself, because its input is a file. In scripts/local-coder/integrator.py, `_review_snapshot(path)` ends with `return tasks`. Before it, drop every task that may not merge yet: read `local_review.FRONTIER_FILE` beside `path` (`path.with_name(...)`, UTF-8 with errors="replace"; a missing file counts as empty), take `local_review.frontier_records(text)[0]`, and keep a task only when `directed.missing_check(by_id[task.id], by_id, verdicts)` is "". `by_id` maps the string ids of `rows` to their rows. Put it in a private function `_checked(tasks, rows, path)` with a docstring. All checks that are there now still run first, on every approved row. Import `directed` and `local_review` like the other siblings.

## Tests
Create tests/aiplatform/test_ad11_integrator_check.py:
Import integrator as tests/aiplatform/test_factory_contracts.py does. Write a status.json with rows that hold every READY_FIELDS field, `state` "review" and `review` "approve".
- A task "ob2" comes through without a verdict file.
- "atlas-1-note" is dropped without the file, with verdict "fix", with another sha, and with reviewer "local"; it comes through with as_is by "claude" for its sha.
- A task "p2" listed in the `replaced_by` of the row "atlas-1-1c" is dropped in the same way.
- So is a task "fx" with `from_atlas` true.
- A broken line in the verdict file doesn't let anything through and doesn't stop "ob2".
- A malformed approved row still raises ValueError.

## Read only these
- `sed -n 1,52p scripts/local-coder/integrator.py`
- `sed -n '/^def ready/,/^def pr_text/p;/^def _review_snapshot/,/^def _check_history/p' scripts/local-coder/integrator.py`
- `sed -n '/^def missing_check/,/^def pick/p' scripts/local-coder/directed.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
