---
id: sc1-slop-comments
kind: fix
priority: 78
allowed_paths:
  - src/aiplatform/development/slop_check.py
  - tests/aiplatform/test_slop_comments.py
checks:
  - python -m pytest -q tests/aiplatform/test_slop_comments.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
  - ruff check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_comments.py
  - ruff format --check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_comments.py
  - mypy src/aiplatform/development/slop_check.py
---
# Find the comments in Python source

## Goal
Implement `comments` in `src/aiplatform/development/slop_check.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_slop_comments.py`. Phase 11.6, the slop check of spec 17.18.

## Read
`sed -n 1,70p src/aiplatform/development/slop_check.py` (module docstring, constants, `Finding`), then `grep -n "^def " src/aiplatform/development/slop_check.py` and `sed -n` the range of `comments` only.

## Do
About 10 tests: comments come back as `(line, text)` with `#` and whitespace stripped; `##  x` gives `x`; a `#` inside a single, double or triple-quoted string is not a comment; an inline comment after code counts; an empty `#` is left out; a shebang counts; unterminated triple quote, bad dedent and an unclosed bracket each raise `ValueError` whose message starts `does not parse`; 2000 nested parentheses raise that `ValueError`, not `RecursionError`; empty source gives `[]`.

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
