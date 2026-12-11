---
id: sc7-slop-report
kind: fix
priority: 78
depends_on: [sc6-slop-forwarding]
allowed_paths:
  - src/aiplatform/development/slop_check.py
  - tests/aiplatform/test_slop_report.py
checks:
  - python -m pytest -q tests/aiplatform/test_slop_report.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
  - ruff check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_report.py
  - ruff format --check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_report.py
  - mypy src/aiplatform/development/slop_check.py
---
# Report slop findings for a set of files

## Goal
Implement `check_source` in `src/aiplatform/development/slop_check.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_slop_report.py`. Phase 11.6, the slop check of spec 17.18.

## Read
`sed -n 1,70p src/aiplatform/development/slop_check.py` (module docstring, constants, `Finding`), then `grep -n "^def " src/aiplatform/development/slop_check.py` and `sed -n` the range of `check_source` only, plus the docstrings only of the five rule functions (already written); call them, do not read their bodies.

## Do
Implement both `check_source` and `check_files` (the last two stubs). About 10 tests: one source with one finding per rule gives all five, sorted by line then by `RULES` order (put two on one line to test the tie); clean source gives `[]`; `check_files` formats `path:line: rule: text`, sorts by path, skips non-`.py` paths, and gives `path:0: parse: does not parse` for a broken file while still checking the others; an empty mapping gives `[]`.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do. Never use `eval`, `exec`, `compile`, `importlib` or `subprocess` in this module (pinned too).
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists, with `sed -n` line ranges.
- In the function you write, delete its `_ = ...` line and its `not_written(...)` call, and the `# noqa: DOC502 ...` comment if the body now raises directly. This is the last stub in the module: also delete the `from aiplatform.development._stub import not_written` import.
- Every test needs a one-line docstring and must be able to fail on a plausible wrong body (no tautologies). Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix` on both files.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
