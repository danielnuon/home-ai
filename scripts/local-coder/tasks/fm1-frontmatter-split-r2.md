---
id: fm1-frontmatter-split-r2
kind: fix
priority: 53
allowed_paths:
  - src/aiplatform/development/docs_checks.py
  - tests/aiplatform/test_docs_frontmatter_split.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_docs_frontmatter_split.py
  - ruff check src/aiplatform/development/docs_checks.py tests/aiplatform/test_docs_frontmatter_split.py
  - ruff format --check src/aiplatform/development/docs_checks.py tests/aiplatform/test_docs_frontmatter_split.py
  - mypy src/aiplatform/development/docs_checks.py
---
# Parse document frontmatter safely

## Goal
Implement `split_frontmatter` in `src/aiplatform/development/docs_checks.py` exactly as its docstring says. Documents are outside input: no `eval`, no YAML library. Tests go in a new file `tests/aiplatform/test_docs_frontmatter_split.py`. Phase 11, decision 235.

## Read
`src/aiplatform/development/docs_checks.py` lines 1-100 only.

## Do
Split a line at its FIRST `:`; the key is the text before it (must match `^[a-z_]+$` with no surrounding spaces), the value the rest. Remove a trailing comment by cutting at the first ` #` (space then `#`) in the value. Tests (about 10), with this document (verbatim) as the main fixture:

```python
DOC = """---
id: ADR-0007
title: Use MLX: fast local inference
type: adr            # adr | prd
status: accepted
covers: [src/gateway/**, docs/a.md]
supersedes: []
created: '2026-10-24'
---
# Body
---
"""
```
Expect `title == "Use MLX: fast local inference"`, `type == "adr"`, `covers == ["src/gateway/**", "docs/a.md"]`, `supersedes == []`, `created == "2026-10-24"`, and the body is `"# Body\n---\n"`.

## Edge cases (must be tested)
No leading `---` -> None; unclosed -> None; a line `just text` -> None; `Key: x` (upper case) -> None; repeated key -> None; blank lines and `# comment` lines are skipped; `\r\n` line endings parse the same; empty document -> None; `[ a , , b ]` -> `["a", "b"]`.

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
