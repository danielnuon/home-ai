---
id: sc8-slop-fuzz
kind: test
priority: 79
depends_on: [sc7-slop-report]
allowed_paths:
  - src/aiplatform/development/slop_check.py
  - tests/aiplatform/test_slop_fuzz.py
checks:
  - python -m pytest -q tests/aiplatform/test_slop_fuzz.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
  - ruff check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_fuzz.py
  - ruff format --check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_fuzz.py
  - mypy src/aiplatform/development/slop_check.py
---
# Fuzz the slop check

## Goal
Implement `check_source` in `src/aiplatform/development/slop_check.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_slop_fuzz.py`. Phase 11.6, the slop check of spec 17.18.

## Read
`sed -n 1,70p src/aiplatform/development/slop_check.py` (module docstring, constants, `Finding`), then `grep -n "^def " src/aiplatform/development/slop_check.py` and `sed -n` the range of `check_source` only, plus the docstrings only of the five rule functions (already written); call them, do not read their bodies.

## Do
Do not change the module; this task writes tests only (if a test exposes a bug, mark it `@pytest.mark.xfail(strict=True, reason="BUG: ...")` and list it in your final message). About 8 Hypothesis tests (`@settings(max_examples=200, deadline=None)`): any `st.text()` makes `check_source` return a list of `Finding` or raise `ValueError`, nothing else; every finding's rule is in `RULES` and its line is between 1 and the number of lines; results are sorted; `check_files` on any mapping of generated paths to text never raises and every line starts with a given path; generated valid Python from simple templates (functions with comments) never raises; deterministic on repeat.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do. Never use `eval`, `exec`, `compile`, `importlib` or `subprocess` in this module (pinned too).
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists, with `sed -n` line ranges.
- In the function you write, delete its `_ = ...` line and its `not_written(...)` call, and the `# noqa: DOC502 ...` comment if the body now raises directly. Leave the `not_written` import: later tasks still use it.
- Every test needs a one-line docstring and must be able to fail on a plausible wrong body (no tautologies). Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix` on both files.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
