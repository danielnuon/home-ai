---
id: sc5-slop-broad-except
kind: fix
priority: 78
depends_on: [sc4-slop-todos]
allowed_paths:
  - src/aiplatform/development/slop_check.py
  - tests/aiplatform/test_slop_broad_except.py
checks:
  - python -m pytest -q tests/aiplatform/test_slop_broad_except.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
  - ruff check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_broad_except.py
  - ruff format --check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_broad_except.py
  - mypy src/aiplatform/development/slop_check.py
---
# Flag broad exception handlers

## Goal
Implement `broad_excepts` in `src/aiplatform/development/slop_check.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_slop_broad_except.py`. Phase 11.6, the slop check of spec 17.18.

## Read
`sed -n 1,70p src/aiplatform/development/slop_check.py` (module docstring, constants, `Finding`), then `grep -n "^def " src/aiplatform/development/slop_check.py` and `sed -n` the range of `broad_excepts` only.

## Do
About 10 tests: bare `except:` with `pass` is found with the `except` line's stripped text; `except Exception:`, `except BaseException as e:`, `except (ValueError, Exception):` and `except builtins.Exception:` are found; `except ValueError:` is not; a broad handler whose body has `raise` or `raise X from e` is not found; a `raise` only inside a nested `def` in the handler does not count; null bytes, bad syntax and 2000 nested parentheses raise `ValueError` starting `does not parse`.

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
