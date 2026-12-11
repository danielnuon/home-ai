---
id: sc3-slop-restating
kind: fix
priority: 78
depends_on: [sc2-slop-narration]
allowed_paths:
  - src/aiplatform/development/slop_check.py
  - tests/aiplatform/test_slop_restating.py
checks:
  - python -m pytest -q tests/aiplatform/test_slop_restating.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
  - ruff check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_restating.py
  - ruff format --check src/aiplatform/development/slop_check.py tests/aiplatform/test_slop_restating.py
  - mypy src/aiplatform/development/slop_check.py
---
# Flag comments that only repeat the next line

## Goal
Implement `restating_comments` in `src/aiplatform/development/slop_check.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_slop_restating.py`. Phase 11.6, the slop check of spec 17.18.

## Read
`sed -n 1,70p src/aiplatform/development/slop_check.py` (module docstring, constants, `Finding`), then `grep -n "^def " src/aiplatform/development/slop_check.py` and `sed -n` the range of `restating_comments` only. Call `comments` (already written); read its docstring only.

## Do
About 10 tests: `# get the user name` above `user_name = get_user()` is found; `# load config file` above `config = load_config_file(path)` is found; a comment giving a reason (`# retry: the API drops the first call`) is not; a one-word comment is not; an inline comment after code is not; blank lines and other comments between comment and code are skipped to the next code line; camelCase identifiers split (`# parse header` above `parseHeader(x)`); stopwords are ignored; a comment on the last line with no code after it is not found; unparseable source raises `ValueError`.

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
