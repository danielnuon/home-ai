---
id: sc6-slop-forwarding
kind: fix
priority: 78
depends_on: [sc5-slop-broad-except]
allowed_paths:
  - src/aiplatform/development/slop_check.py
  - tests/aiplatform/test_slop_forwarding.py
checks:
  - python -m pytest -q tests/aiplatform/test_slop_forwarding.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
  - ruff check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_forwarding.py
  - ruff format --check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_forwarding.py
  - mypy src/aiplatform/development/slop_check.py
---
# Flag functions that only forward their arguments

## Goal
Implement `forwarding_wrappers` in `src/aiplatform/development/slop_check.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_slop_forwarding.py`. Phase 11.6, the slop check of spec 17.18.

## Read
`sed -n 1,70p src/aiplatform/development/slop_check.py` (module docstring, constants, `Finding`), then `grep -n "^def " src/aiplatform/development/slop_check.py` and `sed -n` the range of `forwarding_wrappers` only.

## Do
About 10 tests: `def f(a, b): return g(a, b)` is found with text `f`; a docstring first does not matter; `def m(self, x): return self.inner.m(x)` is found; `async def f(a): return await g(a)` is found; reordered arguments, an extra constant argument, a keyword argument, `*args`, `**kwargs`, keyword-only parameters and a decorated function are not found; a body with two statements is not; nested functions are checked; bad syntax raises `ValueError`.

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
