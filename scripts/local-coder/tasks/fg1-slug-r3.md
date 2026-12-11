---
id: fg1-slug-r3
replaces: [fg1-slug-r2]
kind: fix
priority: 61
allowed_paths:
  - src/aiplatform/development/forge.py
  - tests/aiplatform/test_forge_slug.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_forge_slug.py
  - ruff check src/aiplatform/development/forge.py tests/aiplatform/test_forge_slug.py
  - ruff format --check src/aiplatform/development/forge.py tests/aiplatform/test_forge_slug.py
  - mypy src/aiplatform/development/forge.py
---
# Validate project slugs (short version)

## Goal
Implement `valid_slug` in `src/aiplatform/development/forge.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_forge_slug.py`. Phase 11, decision 235.

## Read
Nothing else: do not open `forge.py` beyond `grep -n "def valid_slug" -A3 src/aiplatform/development/forge.py`.
Two earlier runs ran out of context.

## Do
Replace the two stub lines of `valid_slug` (`_ = (slug, retired)` and `not_written("fg1")`) with this body, verbatim:

```python
    if slug in retired or "--" in slug or slug.endswith("-"):
        return False
    return SLUG.fullmatch(slug) is not None
```
Then write exactly 5 tests in `tests/aiplatform/test_forge_slug.py` (no Hypothesis), run the checks once, and stop.

## Edge cases (must be tested)
`"abc"` ok; `"ab"` too short; 32 chars ok, 33 not; `"1abc"`, `"Abc"`, `"ab_c"`, `"ab--c"`, `"abc-"` refused; a retired slug refused.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, dataclass, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do. An earlier run of this task rewrote the module and was rejected.
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. Other stubs in the file still use `not_written`; keep its import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
