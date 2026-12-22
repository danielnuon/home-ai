---
id: rm2-repo-map
kind: feature
risk: R1
priority: 8
steps: 70
minutes: 50
data_class: public
depends_on: [rm1-signatures]
allowed_paths:
  - scripts/local-coder/repo_map.py
  - tests/aiplatform/test_rm2_repo_map.py
checks:
  - python -m pytest -q tests/aiplatform/test_rm2_repo_map.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/repo_map.py tests/aiplatform/test_rm2_repo_map.py
  - ruff format --check scripts/local-coder/repo_map.py tests/aiplatform/test_rm2_repo_map.py
  - mypy --follow-imports=silent scripts/local-coder/repo_map.py
  - pydoclint scripts/local-coder/repo_map.py
---
# Planner repo map: `repo_map`

## Goal
Write the body of `repo_map` in scripts/local-coder/repo_map.py exactly as its docstring says. Delete only its `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only. This is the last stub: afterwards delete `_not_written` and the `NoReturn` import.

Create tests/aiplatform/test_rm2_repo_map.py. Load the module like tests/aiplatform/test_factory_contracts.py does (copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import repo_map`). Tests:
- A tmp_path tree with two packages and three files gives "## <rel path>" blocks sorted by path, joined by one blank line, ending with one newline.
- A file that does not parse gives "(does not parse)"; a file with only private names is left out; __pycache__ is skipped.
- A package given twice lists each file once.
- A small cap_tokens cuts at a whole line and ends with the TRUNCATED line, and the result (without the final newline) is at most cap_tokens * CHARS_PER_TOKEN characters.
- No .py files gives "".
- ValueError for cap_tokens 0, "/etc", "../x", and a package that is a file or missing.

## Read only these
- `sed -n 1,32p scripts/local-coder/repo_map.py`
- `sed -n '/^def repo_map(/,/^def [a-z]/p' scripts/local-coder/repo_map.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
