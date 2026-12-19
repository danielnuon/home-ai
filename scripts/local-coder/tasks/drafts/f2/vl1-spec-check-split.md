---
id: vl1-spec-check-split
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/spec_check.py
  - tests/aiplatform/test_factory_spec_check_split.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_spec_check_split.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/spec_check.py tests/aiplatform/test_factory_spec_check_split.py
  - ruff format --check scripts/local-coder/spec_check.py tests/aiplatform/test_factory_spec_check_split.py
---
# spec_check: test/code split rule

## Goal
Add the test/code split rule to `scripts/local-coder/spec_check.py` (spec v2 9.3.3).
A spec with `kind: tests` may only list test paths in `allowed_paths`; a spec with
`kind: feature` may list none. Add a new function `split_rule` and call it from
`problems`.

## Read only these
- `sed -n '1,/^def _front/p' scripts/local-coder/spec_check.py` (constants and imports).
- `sed -n '/^def _code_job(/,/^def _bad_escapes(/p' scripts/local-coder/spec_check.py` (the _code_job helper).
- `sed -n '/^def problems(/,/^def read_lines(/p' scripts/local-coder/spec_check.py` (the problems function).

## Rules
- Add a new function `split_rule(lines: list[str]) -> list[str]` that returns one
  problem sentence per violation.
- Call `split_rule` from `problems` after the existing checks.
- `kind: tests` specs: every allowed path must match `^tests/.*\.py$`.
- `kind: feature` specs: `allowed_paths` must be empty (return a problem if non-empty).
- `kind` defaults to `"feature"` when absent.
- Standard library only. No new files other than the test file.
- Keep all existing docstrings and constants unchanged.

## Tests to write
Build front-matter line lists and pass them to `split_rule`.
1. `kind: tests` with `allowed_paths: [tests/foo.py]` → no problems.
2. `kind: tests` with `allowed_paths: [src/bar.py]` → one problem about non-test path.
3. `kind: tests` with `allowed_paths: [tests/foo.py, src/bar.py]` → one problem.
4. `kind: feature` with `allowed_paths: []` → no problems.
5. `kind: feature` with `allowed_paths: [tests/foo.py]` → one problem about feature listing paths.
6. `kind: feature` with `allowed_paths: [src/bar.py]` → one problem.
7. No `kind` key (defaults to feature) with `allowed_paths: [tests/foo.py]` → one problem.
8. `kind: tests` with `allowed_paths: [tests/a.py, tests/b.py]` → no problems.
9. `kind: tests` with `allowed_paths: [tests/foo.txt]` → one problem (not .py).
10. `kind: tests` with `allowed_paths: [tests/sub/foo.py]` → no problems.

## Done when
Every command under `checks` passes.
