---
id: rm1-signatures
kind: feature
risk: R1
priority: 8
steps: 70
minutes: 50
data_class: public
gates: [repo-map-merged]
allowed_paths:
  - scripts/local-coder/repo_map.py
  - tests/aiplatform/test_rm1_signatures.py
checks:
  - python -m pytest -q tests/aiplatform/test_rm1_signatures.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/repo_map.py tests/aiplatform/test_rm1_signatures.py
  - ruff format --check scripts/local-coder/repo_map.py tests/aiplatform/test_rm1_signatures.py
  - mypy --follow-imports=silent scripts/local-coder/repo_map.py
  - pydoclint scripts/local-coder/repo_map.py
---
# Planner repo map: `signatures`

## Goal
Write the body of `signatures` in scripts/local-coder/repo_map.py exactly as its docstring says. Delete only its `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only. Leave `_not_written` defined.

Create tests/aiplatform/test_rm1_signatures.py. Load the module like tests/aiplatform/test_factory_contracts.py does (copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import repo_map`). Tests:
- A module with a documented function, an undocumented function, a class with a documented method and __init__, and private names gives exactly the expected lines in source order (write the expected list out in the test).
- Parameters: "def f(a, b=1, *args, c, **kw)" gives "def f(a, b, *args, c, **kw)"; a method drops self; a classmethod drops cls; keyword-only without *args shows "*,".
- async def gives an "async def" line.
- Only the first docstring line is used, stripped; nested functions inside functions are not listed.
- Invalid source raises SyntaxError.
- A Hypothesis property (max_examples=100): for generated valid identifiers not starting with "_", "def <name>(): pass" gives ["def <name>()"].

## Read only these
- `sed -n 1,32p scripts/local-coder/repo_map.py`
- `sed -n '/^def signatures(/,/^def [a-z]/p' scripts/local-coder/repo_map.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
