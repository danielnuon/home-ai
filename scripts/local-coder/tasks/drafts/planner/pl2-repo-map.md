---
id: pl2-repo-map
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
depends_on: [pl1-signatures]
allowed_paths:
  - scripts/local-coder/repo_map.py
  - tests/aiplatform/test_factory_repo_map_repo_map.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_repo_map_repo_map.py
  - ruff check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_repo_map.py
  - ruff format --check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_repo_map.py
---
# Planner: write `repo_map` function

## Goal
Write the body of `repo_map(root, packages, cap_tokens=6000)` in
`scripts/local-coder/repo_map.py` exactly as its docstring says. This builds a sorted,
token-capped map of the repository's public interface. Create
`tests/aiplatform/test_factory_repo_map_repo_map.py` with the tests below.

## Read only these
- `sed -n '/^def repo_map(/,/^def requirements_spec(/p' scripts/local-coder/repo_map.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass. In the function you write,
  remove only the `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while
  another function in the file still calls it.
- Standard library only. No network, no new files other than the test file.
- Walk every `.py` file under `root` that is inside one of the `packages`.
- Collect signatures via `signatures()`, sort by path then name.
- Truncate output so it fits within `cap_tokens` characters (approximately `cap_tokens * TOKEN_CHAR_RATIO` bytes).
- The output ends with one newline.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "repo_map.py"
_SPEC = importlib.util.spec_from_file_location("repo_map_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
rm = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rm
_SPEC.loader.exec_module(rm)
```

## Tests to write
1. A root with one package `src` containing `a.py` (one `def foo(): """Hello."""`) returns a
   string containing `"def foo():  # Hello."` and `"src/a.py"`.
2. Two packages `src` and `lib` both contribute signatures.
3. A `.py` file outside all listed packages is excluded.
4. With `cap_tokens=100`, the output is truncated to approximately 400 bytes.
5. The output is sorted by path then by definition name.
6. An empty packages list returns an empty string (just a newline).
7. A package directory that does not exist is silently skipped.
8. `repo_map` output ends with exactly one newline.

## Done when
Every command under `checks` passes.
